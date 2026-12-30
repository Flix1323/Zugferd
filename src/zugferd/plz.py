"""PLZ → Ort offline (daten/plz.csv), Ländernamen (daten/laender.json), Straßenvorschläge über OpenPLZ."""
import csv
import json
import re
import urllib.parse
import urllib.request
from functools import cache
from pathlib import Path

DATEN = Path(__file__).parent / "daten"
STRASSEN_LAENDER = {"DE", "AT", "CH"}  # nur dafür hat OpenPLZ Straßen
VORNE = ["DE", "AT", "CH"]  # stehen in der Länderauswahl ganz oben
OHNE_UMLAUTE = str.maketrans("äöüß", "aous")


@cache
def _plz_tabelle() -> dict[str, list[tuple[str, str]]]:
    """Liest plz.csv einmal ein: {plz: [(ort, land), …]}."""
    tabelle = {}
    with open(DATEN / "plz.csv", encoding="utf-8", newline="") as datei:
        zeilen = (zeile for zeile in datei if not zeile.startswith("#"))
        for eintrag in csv.DictReader(zeilen, delimiter=";"):
            tabelle.setdefault(eintrag["plz"], []).append((eintrag["ort"], eintrag["land"]))
    return tabelle


@cache
def _laender() -> dict[str, str]:
    """Liest laender.json einmal ein: {iso: name}."""
    return json.loads((DATEN / "laender.json").read_text(encoding="utf-8"))


def _sortierschluessel(name: str) -> str:
    """Für deutsches Sortieren: „Ägypten“ wie „agypten“, sonst landet Ä hinter Z."""
    return name.casefold().translate(OHNE_UMLAUTE)


def orte_zur_plz(plz: str) -> list[tuple[str, str]]:
    """[(ort, land), …] sortiert; unbekannte PLZ → []. plz.csv wird nur beim ersten Aufruf gelesen."""
    return sorted(_plz_tabelle().get(plz.strip(), []))


def laender() -> list[tuple[str, str]]:
    """[(name, iso), …]: Deutschland, Österreich, Schweiz zuerst, dann alphabetisch (Ä wie A)."""
    rest = [(name, iso) for iso, name in _laender().items() if iso not in VORNE]
    rest.sort(key=lambda eintrag: _sortierschluessel(eintrag[0]))
    return [(_laender()[iso], iso) for iso in VORNE] + rest


def landname(iso: str) -> str:
    """"CH" → "Schweiz"; unbekannter Code → der Code selbst."""
    return _laender().get(iso, iso)


def strassen_vorschlaege(plz: str, anfang: str, land: str = "DE") -> list[str]:
    """Straßennamen von OpenPLZ, sortiert, ohne Duplikate.

    Erst ab 3 Zeichen und nur für DE/AT/CH. Timeout 3 s; bei jedem Netz- oder Antwortfehler → [].
    """
    anfang = _suchbegriff(anfang)
    if len(anfang) < 3 or len(plz.strip()) < 4 or land not in STRASSEN_LAENDER:
        return []
    abfrage = urllib.parse.urlencode({"postalCode": plz.strip(), "name": anfang, "page": 1, "pageSize": 10})
    try:
        with urllib.request.urlopen(f"https://openplzapi.org/{land.lower()}/Streets?{abfrage}", timeout=3) as antwort:
            daten = json.load(antwort)
    except (OSError, ValueError):  # offline, Timeout (beides OSError) oder kaputte Antwort (ValueError)
        return []
    return sorted({_ausgeschrieben(strasse["name"]) for strasse in daten})


def _suchbegriff(anfang: str) -> str:
    """OpenPLZ speichert deutsche Straßen als „…str.“: „Kaufingerstraße 12“ → „Kaufingerstr“."""
    ohne_hausnummer = re.sub(r"\s+\d.*$", "", anfang.strip())
    return re.sub(r"(str)a(?:ss?e?|ße?)?$", r"\1", ohne_hausnummer, flags=re.IGNORECASE)


def _ausgeschrieben(name: str) -> str:
    """„Invalidenstr.“ → „Invalidenstraße“, „Neue Str.“ → „Neue Straße“."""
    if name.endswith("Str."):
        return name[:-4] + "Straße"
    if name.endswith("str."):
        return name[:-4] + "straße"
    return name
