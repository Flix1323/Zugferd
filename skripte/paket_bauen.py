"""Bündelt die Testversion für Anwenderinnen in dist/ZUGFeRD-Rechnung.zip.

    uv run python skripte/paket_bauen.py

Enthält nur, was zum Starten nötig ist: Programm, Beispieldaten, Startdatei, Anleitung – keine Tests, keine Spikes.
"""
import zipfile
from pathlib import Path

PROJEKT = Path(__file__).parent.parent
ZIEL = PROJEKT / "dist" / "ZUGFeRD-Rechnung.zip"
ORDNER_IN_ZIP = "ZUGFeRD-Rechnung"
EINZELN = {  # Pfad im Projekt → Pfad in der ZIP
    "ZUGFeRD starten.bat": "ZUGFeRD starten.bat",
    "docs/Anleitung.html": "Anleitung.html",
    "pyproject.toml": "pyproject.toml",
    "uv.lock": "uv.lock",
    "README.md": "README.md",   # pyproject verweist darauf, ohne README scheitert die Installation
}
ORDNER = ["src", "beispieldaten"]

ZIEL.parent.mkdir(exist_ok=True)
with zipfile.ZipFile(ZIEL, "w", zipfile.ZIP_DEFLATED) as zip_datei:
    for quelle, ziel in EINZELN.items():
        zip_datei.write(PROJEKT / quelle, f"{ORDNER_IN_ZIP}/{ziel}")
    for ordner in ORDNER:
        for datei in sorted((PROJEKT / ordner).rglob("*")):
            if datei.is_file() and "__pycache__" not in datei.parts and datei.suffix != ".pyc":
                zip_datei.write(datei, f"{ORDNER_IN_ZIP}/{datei.relative_to(PROJEKT)}")
print(f"{ZIEL} ({ZIEL.stat().st_size / 1e6:.1f} MB)")
