"""Test-Hilfe: füllt eine Kopie der Beispiel-Vorlage mit Kopfdaten und Positionen."""
import shutil
from datetime import date
from pathlib import Path

import openpyxl

VORLAGE = Path(__file__).parent.parent / "beispieldaten" / "rechnung_vorlage.xlsx"

# Stichwort-Zelle → Wert-Zelle direkt rechts daneben
KOPF_ZELLEN = {
    "nummer": "B12",
    "datum": "D12",
    "leistungsdatum": "F12",
    "projekt": "H12",
    "bestellung": "B13",
    "ust_id": "D13",
}
STANDARD_KOPF = {"nummer": "RE-2026-001", "datum": date(2026, 3, 5), "leistungsdatum": date(2026, 3, 5)}


def fuelle_vorlage(ziel: Path, kopf: dict | None = None, positionen: list[tuple] | None = None) -> Path:
    shutil.copy(VORLAGE, ziel)
    wb = openpyxl.load_workbook(ziel)
    ws = wb.active
    for schluessel, wert in {**STANDARD_KOPF, **(kopf or {})}.items():  # kopf ergänzt/überschreibt
        ws[KOPF_ZELLEN[schluessel]] = wert
    if positionen is not None:
        for zeile in range(16, 20):  # alte Positionen leeren
            for spalte in "ABCDEF":
                ws[f"{spalte}{zeile}"] = None
        if len(positionen) > 4:  # Vorlage hat Platz für 4 → Zeilen einfügen, Zwischensumme rutscht nach unten
            ws.insert_rows(20, len(positionen) - 4)
        for i, (bezeichnung, menge, einheit, preis, ust) in enumerate(positionen):
            zeile = 16 + i
            ws[f"A{zeile}"], ws[f"B{zeile}"], ws[f"C{zeile}"] = bezeichnung, menge, einheit
            ws[f"D{zeile}"], ws[f"F{zeile}"] = preis, ust
    wb.save(ziel)
    return ziel
