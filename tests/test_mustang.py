"""Echte Prüfung mit dem Mustang-Validator (XML + PDF/A).

Wird übersprungen, wenn Java oder werkzeuge/Mustang-CLI-*.jar fehlt.
"""
import re
import shutil
import subprocess
from pathlib import Path

import pytest

from hilfen import fuelle_vorlage
from zugferd.erzeugen import erzeuge
from zugferd.modell import Adresse, Firma, Kunde

WERKZEUGE = Path(__file__).parent.parent / "werkzeuge"
JAVA_KANDIDATEN = [
    shutil.which("java"),
    Path.home() / "Applications/PyCharm.app/Contents/jbr/Contents/Home/bin/java",
    Path.home() / "Applications/Android Studio.app/Contents/jbr/Contents/Home/bin/java",
]


def _java() -> str | None:
    for kandidat in JAVA_KANDIDATEN:
        if kandidat and Path(kandidat).exists() and subprocess.run([kandidat, "-version"], capture_output=True).returncode == 0:
            return str(kandidat)
    return None


JAVA = _java()
MUSTANG = next(WERKZEUGE.glob("Mustang-CLI-*.jar"), None)
pytestmark = pytest.mark.skipif(JAVA is None or MUSTANG is None, reason="Java oder Mustang-JAR fehlt")

FIRMA = Firma("Beispiel Handels GmbH", Adresse("Beispielweg 1", "12345", "Beispielstadt"),
              iban="DE02 1203 0000 0000 2020 51", bankname="Beispielbank", bic="BYLADEM1001",
              ust_id="DE136695976", steuernummer="201/113/40209", handelsregister="HRB 12345",
              geschaeftsfuehrer="Max Beispiel", zahlungsbedingungen="Zahlbar innerhalb von 14 Tagen ohne Abzug.")
INLAND = Kunde("K-1001", "Muster Kunde AG", Adresse("Kundenstraße 15", "60311", "Frankfurt am Main"),
               ust_id="DE123456788")
AUSLAND = Kunde("K-2", "Swiss Client AG", Adresse("Bahnhofstrasse 1", "8001", "Zürich", "CH"),
                steuerfall="ausland_nicht_steuerbar")


@pytest.mark.parametrize("kunde, positionen", [
    (INLAND, [("Ware", 3, "Stk.", 1000, 19), ("Beratung", 2.5, "Std.", 120, 19),
              ("Versand", 1, "psch", 12.9, 7), ("Rabatt", 1, "Stk.", -100, 19)]),
    (AUSLAND, [("Beratung", 4, "Std.", 150, 0), ("Reisekosten", 1, "psch", 89.5, 0)]),
], ids=["inland_mit_rabatt", "schweiz"])
def test_mustang_bewertet_rechnung_als_gueltig(tmp_path, kunde, positionen):
    _, _, pdf = erzeuge(fuelle_vorlage(tmp_path / "r.xlsx", positionen=positionen), kunde, FIRMA)
    pdf_pfad = tmp_path / "rechnung.pdf"
    pdf_pfad.write_bytes(pdf)
    lauf = subprocess.run([JAVA, "-jar", str(MUSTANG), "--action", "validate", "--source", str(pdf_pfad)],
                          capture_output=True, text=True, timeout=120)
    bericht = lauf.stdout
    assert 'isCompliant="true"' in bericht, "PDF/A-3b ungültig"
    status = re.findall(r'<summary status="(\w+)"', bericht)
    assert status and all(s == "valid" for s in status), bericht[-3000:]
