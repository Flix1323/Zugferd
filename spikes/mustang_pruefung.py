"""Erzeugt zwei Testrechnungen (Inland mit Rabatt, Schweiz) und prüft sie mit dem Mustang-Validator.

    uv run python spikes/mustang_pruefung.py
"""
import re
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, "tests")
from hilfen import fuelle_vorlage

from zugferd.erzeugen import erzeuge
from zugferd.modell import Adresse, Firma, Kunde

# ponytail: Java aus PyCharm/Android Studio, falls kein System-Java da ist
JAVA_KANDIDATEN = [
    shutil.which("java"),
    Path.home() / "Applications/PyCharm.app/Contents/jbr/Contents/Home/bin/java",
    Path.home() / "Applications/Android Studio.app/Contents/jbr/Contents/Home/bin/java",
]
MUSTANG = next(Path("werkzeuge").glob("Mustang-CLI-*.jar"))
ORDNER = Path("spikes/mustang")

FIRMA = Firma("Beispiel Handels GmbH", Adresse("Beispielweg 1", "12345", "Beispielstadt"),
              iban="DE02 1203 0000 0000 2020 51", bankname="Beispielbank", bic="BYLADEM1001",
              ust_id="DE136695976", steuernummer="201/113/40209", handelsregister="HRB 12345",
              geschaeftsfuehrer="Max Beispiel", zahlungsbedingungen="Zahlbar innerhalb von 14 Tagen ohne Abzug.")
INLAND = Kunde("K-1001", "Muster Kunde AG", Adresse("Kundenstraße 15", "60311", "Frankfurt am Main"),
               ansprechpartner="Erika Mustermann", ust_id="DE123456788")
AUSLAND = Kunde("K-2", "Swiss Client AG", Adresse("Bahnhofstrasse 1", "8001", "Zürich", "CH"),
                steuerfall="ausland_nicht_steuerbar")

FAELLE = {
    "inland_mit_rabatt": (INLAND, [("Testprodukt 1", 3, "Stk.", 1000, 19), ("Beratung", 2.5, "Std.", 120, 19),
                                   ("Versand", 1, "psch", 12.9, 7), ("Rabatt", 1, "Stk.", -100, 19)]),
    "schweiz": (AUSLAND, [("Beratung", 4, "Std.", 150, 0), ("Reisekosten", 1, "psch", 89.5, 0)]),
}


def java() -> str:
    for kandidat in JAVA_KANDIDATEN:
        if kandidat and Path(kandidat).exists() and subprocess.run([kandidat, "-version"], capture_output=True).returncode == 0:
            return str(kandidat)
    sys.exit("Kein Java gefunden.")


ORDNER.mkdir(exist_ok=True)
for name, (kunde, positionen) in FAELLE.items():
    pdf_pfad = ORDNER / f"{name}.pdf"
    _, summen, pdf = erzeuge(fuelle_vorlage(ORDNER / f"{name}.xlsx", positionen=positionen), kunde, FIRMA)
    pdf_pfad.write_bytes(pdf)
    lauf = subprocess.run([java(), "-jar", str(MUSTANG), "--action", "validate", "--source", str(pdf_pfad)],
                          capture_output=True, text=True)
    bericht = lauf.stdout
    (ORDNER / f"{name}_bericht.xml").write_text(bericht, encoding="utf-8")
    status = re.findall(r'status="(\w+)"', bericht)
    print(f"{name}: brutto {summen.brutto} → {status or lauf.stderr[-500:]}")
