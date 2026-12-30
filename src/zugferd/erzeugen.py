"""Rechnung → XML (factur-x) + PDF (fpdf2) → ZUGFeRD-PDF."""
import argparse
import sys
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path

import facturx
from lxml import etree
from fpdf import FPDF

from zugferd.berechnung import berechne, zeilenbetrag
from zugferd.excel_import import lese_rechnung
from zugferd.modell import Firma, Kunde, Rechnung, RechnungsFehler, Summen
from zugferd.plz import landname
from zugferd.stammdaten import datenordner, lade_firmen, lade_kunden, pruefe_vor_erzeugung

DATEN = Path(__file__).parent / "daten"
SCHRIFT = "DejaVu"
EINHEIT_ANZEIGE = {"H87": "Stk.", "HUR": "Std.", "DAY": "Tag", "KGM": "kg", "MTR": "m", "LS": "psch."}
DEUTSCH = str.maketrans(",.", ".,")


def _verkaeufer(f: Firma, ausland: bool) -> dict:
    """BG-4: Party-Dict der eigenen Firma."""
    verkaeufer = {
        "name": f.name,
        "addr_l1": f.adresse.strasse,
        "postcode": f.adresse.plz,
        "city": f.adresse.ort,
        "country_code": f.adresse.land,
        "tax_identifier": f.steuernummer,
        "legal_identifier": f.handelsregister,
    }
    if not ausland:
        verkaeufer["vat_identifier"] = f.ust_id
    return verkaeufer


def _kaeufer(r: Rechnung, k: Kunde, ausland: bool) -> dict:
    """BG-7: Party-Dict des Kunden, Kundennummer über "identifiers"."""
    kaeufer = {
        "name": k.name,
        "addr_l1": k.adresse.strasse,
        "postcode": k.adresse.plz,
        "city": k.adresse.ort,
        "country_code": k.adresse.land,
        "identifiers": {None: k.kundennummer},
    }
    if not ausland:
        kaeufer["vat_identifier"] = r.kunden_ust_id or k.ust_id
    return kaeufer


def _notizen(f: Firma) -> list[dict]:
    """BG-1: Geschäftsführer und Handelsregister als Notiz mit Code "REG"."""
    notizen = []
    if f.geschaeftsfuehrer:
        notizen.append({"BT-21": "REG", "BT-22": f"Geschäftsführer: {f.geschaeftsfuehrer}"})
    if f.handelsregister:
        notizen.append({"BT-21": "REG", "BT-22": f"Handelsregister: {f.handelsregister}"})
    return notizen


def _positionen(r: Rechnung, ausland: bool) -> list[dict]:
    """BG-25: eine Zeile je Position."""
    kategorie = "O" if ausland else "S"
    zeilen = []
    for nr, p in enumerate(r.positionen, start=1):
        zeile = {
            "BT-126": str(nr),
            "BT-153": p.bezeichnung,
            "BT-129": str(p.menge),
            "BT-130": p.einheit,
            "BT-146": str(p.preis),
            "BT-131": str(zeilenbetrag(p)),
            "BT-151": kategorie,
        }
        if not ausland:
            zeile["BT-152"] = str(p.ust_satz)
        zeilen.append(zeile)
    return zeilen


def _steuerzeilen(s: Summen, f: Firma) -> list[dict]:
    """BG-23: eine Zeile je SteuerZeile."""
    zeilen = []
    for z in s.steuerzeilen:
        zeile = {
            "BT-116": str(z.basis),
            "BT-117": str(z.steuer),
            "BT-118": z.kategorie,
        }
        if z.kategorie == "O":
            zeile |= {"BT-121": "VATEX-EU-O", "BT-120": f.hinweis_nicht_steuerbar}
        else:
            zeile["BT-119"] = str(z.satz)
        zeilen.append(zeile)
    return zeilen


def baue_xml(r: Rechnung, k: Kunde, f: Firma, s: Summen) -> bytes:
    ausland = k.steuerfall == "ausland_nicht_steuerbar"
    daten = {
        "BT-1": r.nummer,
        "BT-2": r.rechnungsdatum,
        "BT-3": "380",                       # Handelsrechnung
        "BT-5": "EUR",
        "BT-72": r.leistungsdatum,
        "BT-9": r.rechnungsdatum + timedelta(days=f.zahlungsziel_tage),
        "BT-20": f.zahlungsbedingungen,
        "BT-81": "58",                       # SEPA-Überweisung
        "BT-84": f.iban.replace(" ", ""),
        "BG-1": _notizen(f),
        "BG-4": _verkaeufer(f, ausland),
        "BG-7": _kaeufer(r, k, ausland),
        "BG-25": _positionen(r, ausland),
        "BG-23": _steuerzeilen(s, f),
        "BT-106": str(s.netto),              # Summe der Positionen
        "BT-109": str(s.netto),              # Steuerbasis
        "BT-110": str(s.steuer),
        "BT-112": str(s.brutto),
        "BT-115": str(s.brutto),             # zu zahlen
    }
    if r.bestellnummer:
        daten["BT-13"] = r.bestellnummer
    if r.projekt:
        daten["BT-11"] = r.projekt
    try:
        return facturx.generate_xml(daten, flavor="factur-x", level="en16931",
                                    check_xsd=True, check_schematron=False)
    except Exception as fehler:
        raise RechnungsFehler(f"XML ungültig: {fehler}") from fehler


# ---------- Sichtbare PDF ----------

def _euro(betrag: Decimal) -> str:
    """Decimal("1234.5") → "1.234,50"."""
    return f"{betrag:,.2f}".translate(DEUTSCH)


def _zahl(wert: Decimal) -> str:
    """Menge/Prozent ohne unnötige Nullen: Decimal("19.00") → "19", Decimal("1000.5") → "1.000,5"."""
    return f"{wert.normalize():,f}".translate(DEUTSCH)


def _datum(d: date) -> str:
    """date(2026, 3, 5) → "05.03.2026"."""
    return f"{d:%d.%m.%Y}"


class _RechnungsPDF(FPDF):
    """FPDF mit PDF/A-3B, DejaVu-Schrift und Firmenfuß + Seitenzahl auf jeder Seite."""

    def __init__(self, firma: Firma):
        super().__init__(enforce_compliance="PDF/A-3B")
        self.firma = firma
        self.add_font(SCHRIFT, "", DATEN / "DejaVuSans.ttf")
        self.add_font(SCHRIFT, "B", DATEN / "DejaVuSans-Bold.ttf")
        self.set_auto_page_break(True, margin=30)

    def footer(self) -> None:
        f = self.firma
        self.set_y(-25)
        self.set_font(SCHRIFT, size=7)

        kontakt = [f.name, f"{f.adresse.strasse}, {f.adresse.plz} {f.adresse.ort}", f.telefon, f.email, f.web]
        self.cell(0, 4, " · ".join(t for t in kontakt if t), align="C", new_x="LMARGIN", new_y="NEXT")

        rechtliches = [f"Geschäftsführer: {f.geschaeftsfuehrer}" if f.geschaeftsfuehrer else "", f.handelsregister]
        self.cell(0, 4, " · ".join(t for t in rechtliches if t), align="C", new_x="LMARGIN", new_y="NEXT")

        self.cell(0, 4, f"Seite {self.page_no()} / {{nb}}", align="R")


def _empfaenger(pdf: FPDF, k: Kunde, f: Firma) -> None:
    """Kleine Absenderzeile, darunter die Anschrift des Kunden."""
    pdf.set_font(SCHRIFT, size=7)
    pdf.cell(0, 4, f"{f.name} · {f.adresse.strasse} · {f.adresse.plz} {f.adresse.ort}",
             new_x="LMARGIN", new_y="NEXT")
    pdf.ln(2)
    pdf.set_font(SCHRIFT, size=10)
    zeilen = [k.name, k.ansprechpartner, k.adresse.strasse, f"{k.adresse.plz} {k.adresse.ort}",
              landname(k.adresse.land) if k.adresse.land != "DE" else ""]
    for zeile in zeilen:
        if zeile:
            pdf.cell(0, 5, zeile, new_x="LMARGIN", new_y="NEXT")
    pdf.ln(10)


def _kopfdaten(pdf: FPDF, r: Rechnung, k: Kunde) -> None:
    """„Rechnung“, darunter Nr., Datum, Leistungsdatum, Projekt, Bestellung, USt-ID Kunde, „Alle Beträge in EUR“."""
    pdf.set_font(SCHRIFT, "B", 16)
    pdf.cell(0, 10, "Rechnung", new_x="LMARGIN", new_y="NEXT")
    pdf.set_font(SCHRIFT, size=10)
    kopf = [
        ("Rechnungsnummer", r.nummer),
        ("Rechnungsdatum", _datum(r.rechnungsdatum)),
        ("Leistungsdatum", _datum(r.leistungsdatum)),
        ("Projekt", r.projekt),
        ("Bestellung", r.bestellnummer),
        ("USt-ID Kunde", r.kunden_ust_id or k.ust_id),
    ]
    for name, wert in kopf:
        if wert:
            pdf.cell(40, 5, f"{name}:")
            pdf.cell(0, 5, wert, new_x="LMARGIN", new_y="NEXT")
    pdf.ln(4)
    pdf.cell(0, 10, "Alle Beträge in EUR", new_x="LMARGIN", new_y="NEXT")


def _tabelle(pdf: FPDF, r: Rechnung) -> None:
    """Pos. | Artikelbezeichnung | Menge | Einheit | Preis/Einheit | Betrag | USt. %"""
    pdf.set_font(SCHRIFT, size=9)
    with pdf.table(
            col_widths=(10, 70, 18, 16, 26, 26, 14),
            text_align=("RIGHT", "LEFT", "RIGHT", "LEFT", "RIGHT", "RIGHT", "RIGHT"),
    ) as tabelle:
        tabelle.row(["Pos.", "Artikelbezeichnung", "Menge", "Einheit", "Preis/Einheit", "Betrag", "USt. %"])
        for nr, p in enumerate(r.positionen, start=1):
            tabelle.row([
                str(nr),
                p.bezeichnung,
                _zahl(p.menge),
                EINHEIT_ANZEIGE.get(p.einheit, p.einheit),
                _euro(p.preis),
                _euro(zeilenbetrag(p)),
                _zahl(p.ust_satz),
            ])


def _summen(pdf: FPDF, s: Summen, f: Firma) -> None:
    """Netto, je Steuerzeile die Umsatzsteuer, Brutto; bei O der Hinweistext."""
    def zeile(text: str, betrag: Decimal, fett: bool = False) -> None:
        pdf.set_font(SCHRIFT, "B" if fett else "", 10)
        pdf.cell(150, 6, text, align="R")
        pdf.cell(0, 6, _euro(betrag), align="R", new_x="LMARGIN", new_y="NEXT")

    pdf.ln(4)
    zeile("Nettobetrag", s.netto)
    for z in s.steuerzeilen:
        if z.kategorie == "O":
            zeile("Umsatzsteuer (nicht steuerbar)", z.steuer)
        else:
            zeile(f"zzgl. Umsatzsteuer {_zahl(z.satz)} % von {_euro(z.basis)}", z.steuer)
    zeile("Rechnungsbetrag ", s.brutto, fett=True)
    if any(z.kategorie == "O" for z in s.steuerzeilen):
        pdf.set_font(SCHRIFT, size=9)
        pdf.multi_cell(0, 5, f.hinweis_nicht_steuerbar, new_x="LMARGIN", new_y="NEXT")


def _zahlung(pdf: FPDF, r: Rechnung, f: Firma) -> None:
    """Zahlungsbedingungen, fällig am, Referenz, Bank, USt-ID/Steuernummer."""
    pdf.ln(6)
    pdf.set_font(SCHRIFT, size=7)
    faellig = r.rechnungsdatum + timedelta(days=f.zahlungsziel_tage)
    bank = [
        f"Bank: {f.bankname}" if f.bankname else "",
        f"IBAN: {f.iban}",
        f"BIC: {f.bic}" if f.bic else "",
    ]
    zeilen = [
        f.zahlungsbedingungen,
        f"Zahlbar bis {_datum(faellig)}",
        f"Referenz: {r.nummer}",
        " · ".join(t for t in bank if t),
        f"USt-ID: {f.ust_id}" if f.ust_id else "",
        f"Steuernummer: {f.steuernummer}" if f.steuernummer else "",
    ]
    for zeile in zeilen:
        if zeile:
            pdf.cell(0, 5, zeile, new_x="LMARGIN", new_y="NEXT")


def baue_pdf(r: Rechnung, k: Kunde, f: Firma, s: Summen) -> bytes:
    pdf = _RechnungsPDF(f)
    pdf.add_page()
    _empfaenger(pdf, k, f)  # Absenderzeile + Anschrift
    _kopfdaten(pdf, r, k)  # „Rechnung“ + Nr./Datum/…
    _tabelle(pdf, r)  # Positionen
    _summen(pdf, s, f)  # Netto, Steuer, Brutto (+ Hinweis bei O)
    _zahlung(pdf, r, f)  # Bedingungen, fällig am, Referenz, Bank, Steuer
    return bytes(pdf.output())


# ---------- Alles zusammen ----------

def _gegenprobe(zugferd: bytes, r: Rechnung, s: Summen) -> None:
    """Liest die XML aus der fertigen PDF zurück und vergleicht sie mit den Daten der sichtbaren Seite."""
    _, xml = facturx.get_xml_from_pdf(zugferd, check_xsd=False)
    baum = etree.fromstring(xml)
    ns = facturx.get_xml_namespaces("factur-x")

    def wert(xpath: str) -> str:
        return baum.findtext(xpath, namespaces=ns)

    summen = "rsm:SupplyChainTradeTransaction/ram:ApplicableHeaderTradeSettlement/" \
             "ram:SpecifiedTradeSettlementHeaderMonetarySummation/"
    vergleich = [
        ("Rechnungsnummer", wert("rsm:ExchangedDocument/ram:ID"), r.nummer),
        ("Rechnungsdatum", wert("rsm:ExchangedDocument/ram:IssueDateTime/udt:DateTimeString"),
         f"{r.rechnungsdatum:%Y%m%d}"),
        ("Nettobetrag", Decimal(wert(summen + "ram:TaxBasisTotalAmount")), s.netto),
        ("Umsatzsteuer", Decimal(wert(summen + "ram:TaxTotalAmount")), s.steuer),
        ("Rechnungsbetrag", Decimal(wert(summen + "ram:GrandTotalAmount")), s.brutto),
        ("Anzahl Positionen", len(baum.findall(".//ram:IncludedSupplyChainTradeLineItem", ns)), len(r.positionen)),
    ]
    abweichungen = [f"{name}: XML {xml_wert}, PDF {pdf_wert}" for name, xml_wert, pdf_wert in vergleich
                    if xml_wert != pdf_wert]
    if abweichungen:
        raise RechnungsFehler("Interner Fehler – PDF und XML stimmen nicht überein:\n" + "\n".join(abweichungen))


def erzeuge(xlsx: Path, kunde: Kunde, firma: Firma) -> tuple[Rechnung, Summen, bytes]:
    rechnung = lese_rechnung(xlsx)
    meldungen = pruefe_vor_erzeugung(rechnung, kunde, firma)
    if meldungen:
        raise RechnungsFehler("Bitte Stammdaten prüfen:\n" + "\n".join(f"– {m}" for m in meldungen))
    summen = berechne(rechnung, kunde)
    xml = baue_xml(rechnung, kunde, firma, summen)
    pdf = baue_pdf(rechnung, kunde, firma, summen)
    zugferd = facturx.generate_from_binary(pdf, xml, flavor="factur-x", level="en16931", check_xsd=True)
    _gegenprobe(zugferd, rechnung, summen)
    return rechnung, summen, zugferd


def main(argv: list[str] | None = None) -> None:
    """uv run zugferd-erzeugen <xlsx> <kundennummer> <ausgabe.pdf> [--stammdaten ORDNER]"""

    parser = argparse.ArgumentParser(prog="zugferd", description="Erzeugt eine ZUGFeRD-Rechnung aus einer Excel-Datei.")
    parser.add_argument("xlsx", type=Path, help="Pfad zur Excel-Rechnung")
    parser.add_argument("kundennummer", help="Kundennummer aus den Stammdaten, z. B. K-1001")
    parser.add_argument("ausgabe", type=Path, help="Wohin die PDF gespeichert wird")
    parser.add_argument("--stammdaten", type=Path, metavar="ORDNER",
                        help="Ordner mit firmen.json/kunden.json (Standard: %%APPDATA%%\\ZUGFeRD bzw. ~/.zugferd)")
    args = parser.parse_args(argv)
    ordner = args.stammdaten or datenordner()
    kunde = next((k for k in lade_kunden(ordner) if k.kundennummer == args.kundennummer), None)
    if kunde is None:
        sys.exit(f"Kunde {args.kundennummer} nicht gefunden.")

    firmen = lade_firmen(ordner)
    if not firmen:
        sys.exit("Keine Firma angelegt.")
    try:
        _, summen, pdf = erzeuge(args.xlsx, kunde, firmen[0])
    except RechnungsFehler as fehler:
        sys.exit(str(fehler))

    args.ausgabe.write_bytes(pdf)
    print(f"{args.ausgabe} geschrieben ({_euro(summen.brutto)} EUR)")


if __name__ == "__main__":
    main()
