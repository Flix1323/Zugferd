"""Baut die sichtbare PDF aus der Beispiel-Excel und öffnet sie.

    uv run python spikes/pdf_vorschau.py
"""
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, "tests")
from hilfen import fuelle_vorlage  # füllt Rechnungsnummer & Datum in eine Kopie der Vorlage

from zugferd.berechnung import berechne
from zugferd.erzeugen import baue_pdf
from zugferd.excel_import import lese_rechnung
from zugferd.modell import Adresse, Firma, Kunde

FIRMA = Firma("Beispiel Handels GmbH", Adresse("Beispielweg 1", "12345", "Beispielstadt"),
              iban="DE02 1203 0000 0000 2020 51", bankname="Beispielbank", bic="BYLADEM1001",
              ust_id="DE136695976", handelsregister="HRB 12345", geschaeftsfuehrer="Max Beispiel",
              zahlungsbedingungen="Zahlbar innerhalb von 14 Tagen ohne Abzug.")
KUNDE = Kunde("K-1001", "Muster Kunde AG", Adresse("Kundenstraße 15", "60311", "Frankfurt am Main"),
              ansprechpartner="Erika Mustermann")

ziel = Path("spikes/vorschau.pdf")
r = lese_rechnung(fuelle_vorlage(ziel.with_suffix(".xlsx")))
ziel.write_bytes(baue_pdf(r, KUNDE, FIRMA, berechne(r, KUNDE)))
print(f"geschrieben: {ziel}")
if sys.platform == "darwin":
    subprocess.run(["open", ziel])
elif sys.platform == "win32":
    subprocess.run(["cmd", "/c", "start", "", ziel])
