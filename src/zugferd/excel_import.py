"""Excel → Rechnung: Kopfdaten über Stichwörter, Positionen über die Kopfzeile."""
from decimal import Decimal, InvalidOperation
from pathlib import Path
import openpyxl
import zipfile
import json
from openpyxl.utils.exceptions import InvalidFileException
from datetime import date, datetime
from zugferd.modell import Rechnung, RechnungsFehler, Position

FELDER = {
    "nummer": ["rechnungsnummer", "rechnungsnr", "re-nr"],
    "rechnungsdatum": ["rechnungsdatum"],
    "leistungsdatum": ["leistungsdatum", "lieferdatum"],
    "bestellnummer": ["bestellung", "bestellnummer"],
    "projekt": ["projekt"],
    "kunden_ust_id": ["ust. id", "ust-id", "ust-id kunde"],
}

SPALTEN = {
    "bezeichnung": ["artikelbezeichnung", "bezeichnung", "beschreibung", "leistung"],
    "menge": ["menge", "anzahl"],
    "einheit": ["einheit", "me"],
    "preis": ["preis/einheit", "einzelpreis", "preis"],
    "ust_satz": ["ust. %", "ust %", "mwst. %", "mwst %", "ust"],
}

DATEN = Path(__file__).parent / "daten"
with open(DATEN / "einheiten.json", encoding="utf-8") as datei:
    EINHEITEN = json.load(datei)

def _wert_fuer_feld(stichwoerter: dict, feld: str):
    for alias in FELDER[feld]:
        if alias in stichwoerter:
            return stichwoerter[alias].offset(column = 1).value
    return None


def _als_datum(wert, feldname: str) -> date:
    if isinstance(wert, datetime):
        return wert.date()
    if isinstance(wert, str):
        wert = wert.strip()
        try:
            return datetime.strptime(wert, "%d.%m.%Y").date()
        except ValueError:
            pass
    raise RechnungsFehler(f"Ungültiges Datum für Feld '{feldname}': {wert}")

def _als_text(wert) -> str | None:
    if wert is None:
        return None
    text = str(wert).strip()
    return text or None

def _als_decimal(wert, beschreibung) -> Decimal:
    if wert is None or (isinstance(wert, str) and not wert.strip()):
        raise RechnungsFehler(f"{beschreibung} fehlt.")
    if isinstance(wert, str):
        text = wert.replace("%", "").replace("€", "").replace(" ", "").replace(".", "").replace(",", ".")
    else:
        text = str(wert)
    try:
        return Decimal(text)
    except InvalidOperation:
        raise RechnungsFehler(f"Ungültiger Betrag: {beschreibung}: {wert}")

def _normalisiere(wert) -> str:
    return str(wert).strip().rstrip(":").strip().lower()

def _einheit_code(wert) -> str:
    schluessel = str(wert).strip().lower().replace(".", "").replace(" ", "")  # "Stk." → "stk"
    code = EINHEITEN.get(schluessel)
    if code is None:
        raise RechnungsFehler(f"Einheit „{wert}“ ist unbekannt. Bitte in daten/einheiten.json ergänzen.")
    return code

def _pflichtfeld(stichwoerter: dict, feld: str, anzeigename: str):
    wert = _wert_fuer_feld(stichwoerter, feld)
    if wert is None or (isinstance(wert, str) and not wert.strip()):
        raise RechnungsFehler(f"{anzeigename} fehlt (Zelle rechts neben „{anzeigename}:“ ist leer).")
    return wert

ENDE = ("zwischensumme", "rechnungssumme", "rechnungsumme", "summe", "gesamt")

def _lese_positionen(ws, stichwoerter: dict):
    kopfzeile = None
    for alias in stichwoerter:
        if alias in SPALTEN["bezeichnung"]:
            zeile = stichwoerter[alias].row
            texte = {_normalisiere(z.value) for z in ws[zeile] if z.value is not None}
            if any(m in texte for m in SPALTEN["menge"]):  # Absicherung: "Menge" in derselben Zeile
                kopfzeile = zeile
                break
    if kopfzeile is None:
        raise RechnungsFehler("Positionstabelle nicht gefunden (Kopfzeile mit „Artikelbezeichnung“ und „Menge“ fehlt).")
    ueberschriften = {_normalisiere(z.value): z.column for z in ws[kopfzeile] if z.value is not None}
    spalte = {}
    for name, aliase in SPALTEN.items():
        for alias in aliase:
            if alias in ueberschriften:
                spalte[name] = ueberschriften[alias]
                break
        else:  # for-else: läuft nur, wenn die Schleife OHNE break endete = nichts gefunden
            raise RechnungsFehler(f"Spalte „{aliase[0]}“ fehlt in der Positionstabelle.")

    positionen = []
    for zeile in ws.iter_rows(min_row=kopfzeile + 1):
        nr = zeile[0].row  # Zeilennummer für Fehlermeldungen
        werte = {name: zeile[s - 1].value for name, s in spalte.items()}  # s - 1: Spalte 1 = Index 0
        erste = _normalisiere(zeile[0].value) if zeile[0].value is not None else ""

        if erste.startswith(ENDE):  # startswith kann ein Tupel prüfen
            return positionen  # ✔ regulär fertig
        if all(v is None for v in werte.values()):
            continue  # komplett leer → überspringen

        bezeichnung = _als_text(werte["bezeichnung"])
        if bezeichnung is None:
            raise RechnungsFehler(f"Zeile {nr}: Artikelbezeichnung fehlt.")
        menge = _als_decimal(werte["menge"], f"Zeile {nr}, Menge")
        einheit = _einheit_code(werte["einheit"])
        preis = _als_decimal(werte["preis"], f"Zeile {nr}, Preis")
        ust_satz = _als_decimal(werte["ust_satz"], f"Zeile {nr}, USt-Satz")
        if menge < 0 and preis < 0:
            raise RechnungsFehler(f"Zeile {nr}: Menge und Preis sind beide negativ. Hierbei handelt es sich wahrscheinlich um einen Tippfehler.")
        if preis < 0:
            menge = -menge
            preis = -preis
        positionen.append(Position(bezeichnung, menge, einheit, preis, ust_satz))

    raise RechnungsFehler("Ende der Positionstabelle nicht gefunden (Zeile „Zwischensumme“ fehlt).")

def lese_rechnung(pfad: Path) -> Rechnung:
    stichwoerter = {}
    try:
        wb = openpyxl.load_workbook(pfad, data_only=True)
    except PermissionError:
        raise RechnungsFehler(f"„{pfad.name}“ ist gerade geöffnet. Bitte in Excel schließen und erneut versuchen.")
    except FileNotFoundError:
        raise RechnungsFehler(f"Datei nicht gefunden: {pfad}")
    except (zipfile.BadZipFile, InvalidFileException):
        raise RechnungsFehler(f"„{pfad.name}“ ist keine gültige Excel-Datei (.xlsx).")
    ws = wb.active
    for zeile in ws.iter_rows():
        for zelle in zeile:
            if isinstance(zelle.value, str):
                stichwoerter[_normalisiere(zelle.value)] = zelle
    nummer = _als_text(_pflichtfeld(stichwoerter, "nummer", "Rechnungsnummer"))
    rechnungsdatum = _als_datum(_pflichtfeld(stichwoerter, "rechnungsdatum", "Rechnungsdatum"), "Rechnungsdatum")
    leistungsdatum = _als_datum(_pflichtfeld(stichwoerter, "leistungsdatum", "Leistungsdatum"), "Leistungsdatum")
    bestellnummer = _als_text(_wert_fuer_feld(stichwoerter, "bestellnummer"))
    projekt = _als_text(_wert_fuer_feld(stichwoerter, "projekt"))
    kunden_ust_id = _als_text(_wert_fuer_feld(stichwoerter, "kunden_ust_id"))
    adressblock = [t for t in (_als_text(ws[f"A{z}"].value) for z in range(4, 9)) if t]
    return Rechnung(
        nummer=nummer,
        rechnungsdatum=rechnungsdatum,
        leistungsdatum=leistungsdatum,
        bestellnummer=bestellnummer,
        projekt=projekt,
        kunden_ust_id=kunden_ust_id,
        positionen=_lese_positionen(ws, stichwoerter),
        adressblock=adressblock,
    )
