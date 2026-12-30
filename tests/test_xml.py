from datetime import date
from decimal import Decimal

import facturx
import pytest
from lxml import etree

from zugferd.berechnung import berechne
from zugferd.erzeugen import baue_xml
from zugferd.modell import Adresse, Firma, Kunde, Position, Rechnung, RechnungsFehler

NS = facturx.get_xml_namespaces("factur-x")   # {"rsm": ..., "ram": ..., "udt": ..., ...}
SUMMEN = "//ram:SpecifiedTradeSettlementHeaderMonetarySummation"
VERKAEUFER = "//ram:SellerTradeParty"
KAEUFER = "//ram:BuyerTradeParty"


# ---------- Hilfen zum Auslesen ----------

def texte(xml: bytes, xpath: str) -> list[str]:
    # Elemente liefern .text, Attribute (…/@unitCode) kommen schon als String
    return [e if isinstance(e, str) else e.text for e in etree.fromstring(xml).xpath(xpath, namespaces=NS)]


def text(xml: bytes, xpath: str) -> str | None:
    treffer = texte(xml, xpath)
    return treffer[0] if treffer else None


def zahlen(xml: bytes, xpath: str) -> list[Decimal]:
    # Vergleich als Zahl: "19", "19.0" und "19.00" sind in der XML alle gültig
    return [Decimal(t) for t in texte(xml, xpath)]


# ---------- Testfälle ----------

def firma(**aenderungen) -> Firma:
    # Verkäufer wie in der FeRD-Musterrechnung E05
    werte = dict(name="Lieferant GmbH", adresse=Adresse("Lieferantenstraße 20", "80333", "München"),
                 iban="DE02 1203 0000 0000 2020 51", ust_id="DE136695976", steuernummer="201/113/40209",
                 handelsregister="HRB 12345", geschaeftsfuehrer="Hans Muster",
                 zahlungsbedingungen="Zahlbar innerhalb 30 Tagen netto.", zahlungsziel_tage=30)
    werte.update(aenderungen)
    return Firma(**werte)


INLAND = Kunde("GE2020211", "Kunden AG Mitte", Adresse("Kundenstraße 15", "69876", "Frankfurt"),
               ust_id="DE123456789")
AUSLAND = Kunde("K-2", "Swiss Client AG", Adresse("Bahnhofstrasse 1", "8001", "Zürich", "CH"),
                ust_id="CHE-123.456.788", steuerfall="ausland_nicht_steuerbar")


def rechnung(positionen=None, **aenderungen) -> Rechnung:
    if positionen is None:   # E05: 20 × 9,90 @ 19 %, 50 × 5,50 @ 7 %
        positionen = [Position("Trennblätter A4", Decimal("20"), "H87", Decimal("9.90"), Decimal("19")),
                      Position("Joghurt Banane", Decimal("50"), "H87", Decimal("5.50"), Decimal("7"))]
    werte = dict(nummer="471102", rechnungsdatum=date(2026, 3, 5), leistungsdatum=date(2026, 3, 5),
                 positionen=positionen)
    werte.update(aenderungen)
    return Rechnung(**werte)


def xml_fuer(r: Rechnung, k: Kunde = INLAND, f: Firma | None = None) -> bytes:
    f = f or firma()
    return baue_xml(r, k, f, berechne(r, k))


# ---------- Inland (wie E05) ----------

def test_gibt_bytes_zurueck():
    assert isinstance(xml_fuer(rechnung()), bytes)


def test_kopfdaten():
    xml = xml_fuer(rechnung())
    assert text(xml, "//rsm:ExchangedDocumentContext//ram:ID") == "urn:cen.eu:en16931:2017"
    assert text(xml, "//rsm:ExchangedDocument/ram:ID") == "471102"
    assert text(xml, "//rsm:ExchangedDocument/ram:TypeCode") == "380"
    assert text(xml, "//rsm:ExchangedDocument/ram:IssueDateTime/udt:DateTimeString") == "20260305"
    assert text(xml, "//ram:ActualDeliverySupplyChainEvent//udt:DateTimeString") == "20260305"
    assert text(xml, "//ram:InvoiceCurrencyCode") == "EUR"


def test_summen_wie_e05():
    xml = xml_fuer(rechnung())
    assert text(xml, f"{SUMMEN}/ram:LineTotalAmount") == "473.00"
    assert text(xml, f"{SUMMEN}/ram:TaxBasisTotalAmount") == "473.00"
    assert text(xml, f"{SUMMEN}/ram:TaxTotalAmount") == "56.87"
    assert text(xml, f"{SUMMEN}/ram:GrandTotalAmount") == "529.87"
    assert text(xml, f"{SUMMEN}/ram:DuePayableAmount") == "529.87"


def test_steueraufschluesselung_wie_e05():
    xml = xml_fuer(rechnung())
    steuer = "//ram:ApplicableHeaderTradeSettlement/ram:ApplicableTradeTax"
    assert texte(xml, f"{steuer}/ram:CategoryCode") == ["S", "S"]
    assert zahlen(xml, f"{steuer}/ram:RateApplicablePercent") == [Decimal("7"), Decimal("19")]
    assert texte(xml, f"{steuer}/ram:BasisAmount") == ["275.00", "198.00"]
    assert texte(xml, f"{steuer}/ram:CalculatedAmount") == ["19.25", "37.62"]


def test_positionen():
    xml = xml_fuer(rechnung())
    zeile = "//ram:IncludedSupplyChainTradeLineItem"
    assert texte(xml, f"{zeile}//ram:LineID") == ["1", "2"]
    assert texte(xml, f"{zeile}/ram:SpecifiedTradeProduct/ram:Name") == ["Trennblätter A4", "Joghurt Banane"]
    assert texte(xml, f"{zeile}//ram:BilledQuantity/@unitCode") == ["H87", "H87"]
    assert zahlen(xml, f"{zeile}//ram:BilledQuantity") == [Decimal("20"), Decimal("50")]
    assert zahlen(xml, f"{zeile}//ram:NetPriceProductTradePrice/ram:ChargeAmount") == [Decimal("9.90"), Decimal("5.50")]
    assert texte(xml, f"{zeile}//ram:LineTotalAmount") == ["198.00", "275.00"]
    assert zahlen(xml, f"{zeile}//ram:ApplicableTradeTax/ram:RateApplicablePercent") == [Decimal("19"), Decimal("7")]


def test_rabattzeile_hat_negative_menge_und_positiven_preis():
    r = rechnung([Position("Ware", Decimal("20"), "H87", Decimal("9.90"), Decimal("19")),
                  Position("Rabatt", Decimal("-1"), "H87", Decimal("50"), Decimal("19"))])
    xml = xml_fuer(r)
    zeile = "//ram:IncludedSupplyChainTradeLineItem[2]"
    assert zahlen(xml, f"{zeile}//ram:BilledQuantity") == [Decimal("-1")]
    assert zahlen(xml, f"{zeile}//ram:NetPriceProductTradePrice/ram:ChargeAmount") == [Decimal("50")]
    assert text(xml, f"{zeile}//ram:LineTotalAmount") == "-50.00"


def test_zahlung():
    xml = xml_fuer(rechnung())
    assert text(xml, "//ram:SpecifiedTradeSettlementPaymentMeans/ram:TypeCode") == "58"
    assert text(xml, "//ram:PayeePartyCreditorFinancialAccount/ram:IBANID") == "DE02120300000000202051"   # ohne Leerzeichen
    assert text(xml, "//ram:SpecifiedTradePaymentTerms/ram:Description") == "Zahlbar innerhalb 30 Tagen netto."
    assert text(xml, "//ram:SpecifiedTradePaymentTerms/ram:DueDateDateTime/udt:DateTimeString") == "20260404"   # 05.03. + 30 Tage


def test_verkaeufer():
    xml = xml_fuer(rechnung())
    assert text(xml, f"{VERKAEUFER}/ram:Name") == "Lieferant GmbH"
    assert text(xml, f"{VERKAEUFER}//ram:LineOne") == "Lieferantenstraße 20"
    assert text(xml, f"{VERKAEUFER}//ram:PostcodeCode") == "80333"
    assert text(xml, f"{VERKAEUFER}//ram:CityName") == "München"
    assert text(xml, f"{VERKAEUFER}//ram:CountryID") == "DE"
    assert text(xml, f"{VERKAEUFER}//ram:ID[@schemeID='VA']") == "DE136695976"
    assert text(xml, f"{VERKAEUFER}//ram:ID[@schemeID='FC']") == "201/113/40209"


def test_kaeufer_mit_kundennummer():
    xml = xml_fuer(rechnung())
    assert text(xml, f"{KAEUFER}/ram:ID") == "GE2020211"
    assert text(xml, f"{KAEUFER}/ram:Name") == "Kunden AG Mitte"
    assert text(xml, f"{KAEUFER}//ram:CityName") == "Frankfurt"
    assert text(xml, f"{KAEUFER}//ram:ID[@schemeID='VA']") == "DE123456789"


def test_ust_id_aus_excel_hat_vorrang():
    xml = xml_fuer(rechnung(kunden_ust_id="DE136695976"))
    assert text(xml, f"{KAEUFER}//ram:ID[@schemeID='VA']") == "DE136695976"


def test_handelsregister_und_geschaeftsfuehrer_als_reg_notiz():
    xml = xml_fuer(rechnung())
    notizen = texte(xml, "//ram:IncludedNote[ram:SubjectCode='REG']/ram:Content")
    assert any("Hans Muster" in n for n in notizen)
    assert any("HRB 12345" in n for n in notizen)


def test_ohne_geschaeftsfuehrer_und_register_keine_notiz():
    xml = xml_fuer(rechnung(), f=firma(geschaeftsfuehrer=None, handelsregister=None))
    assert texte(xml, "//ram:IncludedNote") == []


def test_bestellnummer_und_projekt():
    xml = xml_fuer(rechnung(bestellnummer="4711", projekt="Umbau"))
    assert text(xml, "//ram:BuyerOrderReferencedDocument/ram:IssuerAssignedID") == "4711"
    assert text(xml, "//ram:SpecifiedProcuringProject/ram:ID") == "Umbau"


def test_ohne_bestellnummer_und_projekt_keine_knoten():
    xml = xml_fuer(rechnung())
    assert text(xml, "//ram:BuyerOrderReferencedDocument") is None
    assert text(xml, "//ram:SpecifiedProcuringProject") is None


# ---------- Ausland (nicht steuerbar, Kategorie O) ----------

def ausland_xml() -> bytes:
    r = rechnung([Position("Beratung", Decimal("2"), "HUR", Decimal("50"), Decimal("0")),
                  Position("Reisekosten", Decimal("1"), "LS", Decimal("25.50"), Decimal("0"))])
    return xml_fuer(r, AUSLAND)


def test_ausland_kategorie_o_ohne_steuersatz():
    xml = ausland_xml()
    assert set(texte(xml, "//ram:CategoryCode")) == {"O"}      # Positionen und Aufschlüsselung
    assert texte(xml, "//ram:RateApplicablePercent") == []     # bei O kein Satz
    assert text(xml, f"{SUMMEN}/ram:TaxTotalAmount") == "0.00"
    assert text(xml, f"{SUMMEN}/ram:GrandTotalAmount") == "125.50"


def test_ausland_befreiungsgrund():
    xml = ausland_xml()
    steuer = "//ram:ApplicableHeaderTradeSettlement/ram:ApplicableTradeTax"
    assert text(xml, f"{steuer}/ram:ExemptionReasonCode") == "VATEX-EU-O"
    assert text(xml, f"{steuer}/ram:ExemptionReason") == "Nicht im Inland steuerbare Leistung."


def test_ausland_keine_ust_ids_aber_handelsregister():
    xml = ausland_xml()
    assert texte(xml, "//ram:ID[@schemeID='VA']") == []        # BR-O-02: weder Verkäufer noch Käufer
    assert text(xml, f"{VERKAEUFER}/ram:SpecifiedLegalOrganization/ram:ID") == "HRB 12345"


# ---------- Fehler ----------

def test_ungueltige_daten_werden_rechnungsfehler():
    r = rechnung([Position("Ware", Decimal("1"), "", Decimal("10"), Decimal("19"))])   # Einheit fehlt
    with pytest.raises(RechnungsFehler, match="XML"):
        xml_fuer(r)
