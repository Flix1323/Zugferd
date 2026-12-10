"""Excel → Rechnung: Kopfdaten über Stichwörter, Positionen über die Kopfzeile."""
from pathlib import Path
import openpyxl
from datetime import date, datetime

from zugferd.modell import Rechnung, RechnungsFehler

FELDER = {
    "nummer": ["rechnungsnummer", "rechnungsnr", "re-nr"],
    "datum": ["rechnungsdatum"],
    "leistungsdatum": ["leistungsdatum", "lieferdatum"],
    "bestellnummer": ["bestellung", "bestellnummer"],
    "projekt": ["projekt"],
    "kunden_ust_id": ["ust. id", "ust-id", "ust-id kunde"],
}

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

def _normalisiere(wert) -> str:
    return str(wert).strip().rstrip(":").strip().lower()

def lese_rechnung(pfad: Path) -> Rechnung:
    stichwoerter = {}
    wb = openpyxl.load_workbook(pfad, data_only=True)
    ws = wb.active
    for zeile in ws.iter_rows():
        for zelle in zeile:
            if isinstance(zelle.value, str):
                stichwoerter[_normalisiere(zelle.value)] = zelle
    nummer = _wert_fuer_feld(stichwoerter, "nummer")
    datum = _wert_fuer_feld(stichwoerter, "datum")
    leistungsdatum = _wert_fuer_feld(stichwoerter, "leistungsdatum")
    bestellnummer = _wert_fuer_feld(stichwoerter, "bestellnummer")
    projekt = _wert_fuer_feld(stichwoerter, "projekt")
    kunden_ust_id = _wert_fuer_feld(stichwoerter, "kunden_ust_id")
    return Rechnung(
        nummer=nummer,
        datum=datum,
        leistungsdatum=leistungsdatum,
        bestellnummer=bestellnummer,
        projekt=projekt,
        kunden_ust_id=kunden_ust_id,
        postleitzahl=[]
    )
