"""Gleicht die fertige ZUGFeRD-PDF ab: Steht jede Angabe der eingebetteten XML auch sichtbar auf der Rechnung?"""
from datetime import datetime
from decimal import Decimal
from io import BytesIO

import facturx
import pytest
from lxml import etree
from pypdf import PdfReader

from hilfen import fuelle_vorlage
from test_pdf import AUSLAND, FIRMA, INLAND
from zugferd.erzeugen import _euro, _zahl, erzeuge

NS = facturx.get_xml_namespaces("factur-x")

FAELLE = {
    "vorlage": (INLAND, None),
    "rabatt_und_zwei_saetze": (INLAND, [("Ware", 3, "Stk.", 1000, 19), ("Beratung", 2.5, "Std.", 120, 19),
                                        ("Versand", 1, "psch", 12.9, 7), ("Rabatt", 1, "Stk.", -100, 19)]),
    "ausland": (AUSLAND, [("Beratung", 4, "Std.", 150, 0), ("Reisekosten", 1, "psch", 89.5, 0)]),
    "mehrseitig": (INLAND, [(f"Position {i}", i, "Stk.", 9.99, 19) for i in range(1, 61)]),
}


@pytest.fixture(params=FAELLE, ids=list(FAELLE))
def rechnung(request, tmp_path):
    kunde, positionen = FAELLE[request.param]
    _, _, pdf = erzeuge(fuelle_vorlage(tmp_path / "r.xlsx", positionen=positionen), kunde, FIRMA)
    _, xml = facturx.get_xml_from_pdf(pdf, check_xsd=False)
    text = "\n".join(seite.extract_text() for seite in PdfReader(BytesIO(pdf)).pages)
    return etree.fromstring(xml), text


def werte(baum, xpath: str) -> list[str]:
    return [e if isinstance(e, str) else e.text for e in baum.xpath(xpath, namespaces=NS)]


def betrag(t: str) -> str:
    return _euro(Decimal(t))


def datum(t: str) -> str:
    return datetime.strptime(t, "%Y%m%d").strftime("%d.%m.%Y")


def test_kopf(rechnung):
    baum, text = rechnung
    assert werte(baum, "//rsm:ExchangedDocument/ram:ID")[0] in text
    assert datum(werte(baum, "//rsm:ExchangedDocument/ram:IssueDateTime/udt:DateTimeString")[0]) in text
    assert datum(werte(baum, "//ram:ActualDeliverySupplyChainEvent//udt:DateTimeString")[0]) in text
    assert datum(werte(baum, "//ram:DueDateDateTime/udt:DateTimeString")[0]) in text


def test_parteien_und_bank(rechnung):
    baum, text = rechnung
    for xpath in ("//ram:SellerTradeParty/ram:Name", "//ram:BuyerTradeParty/ram:Name",
                  "//ram:BuyerTradeParty//ram:LineOne", "//ram:BuyerTradeParty//ram:CityName"):
        assert werte(baum, xpath)[0] in text, xpath
    iban = werte(baum, "//ram:IBANID")[0]
    assert iban in text.replace(" ", "")          # auf Papier mit Leerzeichen gruppiert


def test_jede_position(rechnung):
    baum, text = rechnung
    zeilen = baum.xpath("//ram:IncludedSupplyChainTradeLineItem", namespaces=NS)
    assert zeilen
    for z in zeilen:
        name = werte(z, "ram:SpecifiedTradeProduct/ram:Name")[0]
        menge = _zahl(Decimal(werte(z, ".//ram:BilledQuantity")[0]))
        preis = betrag(werte(z, ".//ram:NetPriceProductTradePrice/ram:ChargeAmount")[0])
        summe = betrag(werte(z, ".//ram:LineTotalAmount")[0])
        zeile = next((t for t in text.splitlines() if f" {name} " in f" {t} "), None)
        assert zeile, f"Position „{name}“ fehlt auf der PDF"
        for erwartet in (menge, preis, summe):
            assert erwartet in zeile, f"{name}: {erwartet} fehlt in „{zeile}“"


def test_steuern_und_summen(rechnung):
    baum, text = rechnung
    steuerzeilen = baum.xpath("//ram:ApplicableHeaderTradeSettlement/ram:ApplicableTradeTax", namespaces=NS)
    for steuer in steuerzeilen:
        assert betrag(werte(steuer, "ram:CalculatedAmount")[0]) in text
        if werte(steuer, "ram:CategoryCode")[0] == "S":
            assert f"{_zahl(Decimal(werte(steuer, 'ram:RateApplicablePercent')[0]))} % von " \
                   f"{betrag(werte(steuer, 'ram:BasisAmount')[0])}" in text
        else:
            assert werte(steuer, "ram:ExemptionReason")[0] in text
    summen = "//ram:SpecifiedTradeSettlementHeaderMonetarySummation"
    for feld in ("TaxBasisTotalAmount", "GrandTotalAmount"):
        assert betrag(werte(baum, f"{summen}/ram:{feld}")[0]) in text, feld
    # Gesamtsteuer steht nicht extra auf dem Papier, ergibt sich aber aus den sichtbaren Beträgen je Satz
    sichtbar = sum(Decimal(werte(s, "ram:CalculatedAmount")[0]) for s in steuerzeilen)
    assert Decimal(werte(baum, f"{summen}/ram:TaxTotalAmount")[0]) == sichtbar
