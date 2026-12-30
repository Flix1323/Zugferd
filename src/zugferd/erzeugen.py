"""Rechnung → XML (factur-x) + PDF (fpdf2) → ZUGFeRD-PDF."""
from datetime import timedelta

import facturx

from zugferd.berechnung import zeilenbetrag
from zugferd.modell import Firma, Kunde, Rechnung, RechnungsFehler, Summen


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
