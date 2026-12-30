"""Erzeugt src/zugferd/daten/plz.csv (plz;ort;land) aus den GeoNames-Postleitzahlen für DE, AT, CH, LI.

    uv run python skripte/erzeuge_plz_csv.py
"""
import csv
import io
import urllib.request
import zipfile
from pathlib import Path

LAENDER = ["DE", "AT", "CH", "LI"]
ZIEL = Path(__file__).parent.parent / "src" / "zugferd" / "daten" / "plz.csv"

eintraege = set()
for land in LAENDER:
    with urllib.request.urlopen(f"https://download.geonames.org/export/zip/{land}.zip", timeout=60) as antwort:
        archiv = zipfile.ZipFile(io.BytesIO(antwort.read()))
    text = archiv.read(f"{land}.txt").decode("utf-8")
    for spalten in csv.reader(io.StringIO(text), delimiter="\t"):
        eintraege.add((spalten[1], spalten[2], spalten[0]))   # plz, ort, land
    print(f"{land}: fertig")

with open(ZIEL, "w", encoding="utf-8", newline="") as datei:
    datei.write("# Quelle: GeoNames (geonames.org), Lizenz CC BY 4.0\n")
    schreiber = csv.writer(datei, delimiter=";")
    schreiber.writerow(["plz", "ort", "land"])
    schreiber.writerows(sorted(eintraege))
print(f"{ZIEL}: {len(eintraege)} Einträge")
