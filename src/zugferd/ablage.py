"""Speichern unter, Archivieren (nie überschreiben, archiv.csv), Drucken."""
import csv
import hashlib
import os
import re
import stat
import subprocess
import sys
from datetime import datetime
from pathlib import Path

from zugferd.modell import Kunde, Rechnung, RechnungsFehler, Summen
from zugferd.stammdaten import datenordner

SPALTEN = ["rechnungsnummer", "rechnungsdatum", "kunde", "brutto", "archiviert_am", "sha256"]
ERSETZEN = str.maketrans({zeichen: "-" for zeichen in '\\/:*?"<>| '})  # unter Windows verbotene Zeichen + Leerzeichen


def dateiname(r: Rechnung, k: Kunde) -> str:
    """"RE-<nummer>_<kundenname>.pdf"; Leerzeichen und \\/:*?"<>| werden zu "-"."""
    nummer = r.nummer if r.nummer.upper().startswith("RE") else f"RE-{r.nummer}"
    return f"{nummer}_{k.name}".translate(ERSETZEN) + ".pdf"


def speichere(pdf: bytes, ziel: Path) -> None:
    """Datei schreiben; ist sie gesperrt (z. B. in Acrobat geöffnet) → RechnungsFehler."""
    try:
        ziel.write_bytes(pdf)
    except PermissionError as fehler:
        raise RechnungsFehler(f"„{ziel.name}“ kann nicht gespeichert werden – ist die Datei noch geöffnet?") from fehler


def archiviere(pdf: bytes, r: Rechnung, k: Kunde, s: Summen, archivordner: Path) -> Path:
    """Ablage unter <archivordner>/<jahr>/<dateiname>, schreibgeschützt, Zeile in archiv.csv.

    Nie überschreiben: Nummer schon in archiv.csv oder Datei schon vorhanden → RechnungsFehler, nichts wird geschrieben.
    """
    liste = archivordner / "archiv.csv"
    if liste.exists():
        with open(liste, encoding="utf-8-sig", newline="") as datei:
            if any(zeile["rechnungsnummer"] == r.nummer for zeile in csv.DictReader(datei, delimiter=";")):
                raise RechnungsFehler(f"Rechnung {r.nummer} ist bereits archiviert.")
    ziel = archivordner / str(r.rechnungsdatum.year) / dateiname(r, k)
    if ziel.exists():
        raise RechnungsFehler(f"„{ziel.name}“ liegt schon im Archiv.")
    ziel.parent.mkdir(parents=True, exist_ok=True)
    ziel.write_bytes(pdf)
    ziel.chmod(stat.S_IREAD)
    neu = not liste.exists()
    with open(liste, "a", encoding="utf-8-sig", newline="") as datei:
        schreiber = csv.writer(datei, delimiter=";")
        if neu:
            schreiber.writerow(SPALTEN)
        schreiber.writerow([
            r.nummer,
            r.rechnungsdatum.isoformat(),
            k.name,
            str(s.brutto),
            datetime.now().isoformat(timespec="seconds"),
            hashlib.sha256(pdf).hexdigest(),
        ])
    return ziel


def drucke(pfad: Path) -> None:
    """Windows: os.startfile(pfad, "print"); sonst: lp. Fehlschlag → RechnungsFehler."""
    try:
        if sys.platform == "win32":
            os.startfile(pfad, "print")
        else:
            subprocess.run(["lp", str(pfad)], check=True, capture_output=True)
    except (OSError, subprocess.CalledProcessError) as fehler:
        raise RechnungsFehler(f"Drucken fehlgeschlagen: {fehler}") from fehler


def oeffne(pfad: Path) -> None:
    """Im Standard-PDF-Programm öffnen. Windows: os.startfile(pfad); macOS: open; Linux: xdg-open. Fehlschlag → RechnungsFehler."""
    try:
        if sys.platform == "win32":
            os.startfile(pfad)
        else:
            programm = "open" if sys.platform == "darwin" else "xdg-open"
            subprocess.run([programm, str(pfad)], check=True, capture_output=True)
    except (OSError, subprocess.CalledProcessError) as fehler:
        raise RechnungsFehler(f"Vorschau ließ sich nicht öffnen: {fehler}") from fehler
