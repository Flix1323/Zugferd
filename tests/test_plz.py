import io
import json
import urllib.error

import pytest

import zugferd.plz as plz
from zugferd.plz import landname, laender, orte_zur_plz, strassen_vorschlaege


# ---------- PLZ → Ort (offline) ----------

def test_plz_berlin():
    assert orte_zur_plz("10115") == [("Berlin", "DE")]


def test_plz_mehrdeutig_ueber_laendergrenzen():
    orte = orte_zur_plz("1010")
    assert ("Lausanne", "CH") in orte
    assert any(ort.startswith("Wien") and land == "AT" for ort, land in orte)
    assert orte == sorted(orte)


def test_plz_mit_leerzeichen():
    assert orte_zur_plz(" 8001 ") == [("Zürich", "CH")]


def test_plz_unbekannt():
    assert orte_zur_plz("00000") == []
    assert orte_zur_plz("") == []


def test_plz_liechtenstein():
    assert ("Vaduz", "LI") in orte_zur_plz("9490")


# ---------- Länder ----------

def test_laender_reihenfolge():
    liste = laender()
    assert [iso for _, iso in liste[:3]] == ["DE", "AT", "CH"]
    assert liste[0] == ("Deutschland", "DE")


def test_laender_alphabetisch_mit_umlauten():
    namen = [name for name, _ in laender()[3:]]
    assert namen.index("Ägypten") < namen.index("Albanien")        # Ä wie A, nicht hinter Z
    assert namen.index("Belgien") < namen.index("Zypern")


def test_laender_ohne_doppelte():
    isos = [iso for _, iso in laender()]
    assert len(isos) == len(set(isos))


def test_landname():
    assert landname("CH") == "Schweiz"
    assert landname("DE") == "Deutschland"
    assert landname("XX") == "XX"                                   # unbekannt → Code selbst


# ---------- Straßenvorschläge (online, OpenPLZ) ----------

class FalscheAntwort(io.BytesIO):
    """Ersetzt die Antwort von urlopen; funktioniert auch mit „with … as antwort“."""


@pytest.fixture
def anfragen(monkeypatch):
    """Fängt alle Anfragen ab und antwortet mit zwei Straßen (eine doppelt)."""
    urls = []

    def falsches_urlopen(url, timeout=None):
        urls.append((url, timeout))
        daten = [{"name": "Invalidenstr."}, {"name": "Invalidenpark"}, {"name": "Invalidenstr."}]
        return FalscheAntwort(json.dumps(daten).encode("utf-8"))

    monkeypatch.setattr(plz.urllib.request, "urlopen", falsches_urlopen)
    return urls


def test_strassen_vorschlaege(anfragen):
    assert strassen_vorschlaege("10115", "Inval") == ["Invalidenpark", "Invalidenstraße"]  # sortiert, ohne Duplikate, ausgeschrieben
    url, timeout = anfragen[0]
    assert url.startswith("https://openplzapi.org/de/Streets?")
    assert "postalCode=10115" in url and "name=Inval" in url
    assert timeout == 3


def test_strassen_land_bestimmt_den_pfad(anfragen):
    strassen_vorschlaege("8001", "Bahnhof", "CH")
    strassen_vorschlaege("1010", "Ring", "AT")
    assert "/ch/Streets?" in anfragen[0][0] and "/at/Streets?" in anfragen[1][0]


def test_strassen_umlaut_wird_kodiert(anfragen):
    strassen_vorschlaege("80331", "Schäff")
    assert "Sch%C3%A4ff" in anfragen[0][0]


def test_strassen_erst_ab_drei_zeichen(anfragen):
    assert strassen_vorschlaege("10115", "In") == []
    assert strassen_vorschlaege("10115", "  In ") == []
    assert anfragen == []                                             # keine Anfrage rausgegangen


def test_strassen_nur_fuer_de_at_ch(anfragen):
    assert strassen_vorschlaege("9490", "Städtle", "LI") == []
    assert anfragen == []


@pytest.mark.parametrize("fehler", [urllib.error.URLError("offline"), TimeoutError("zu langsam")])
def test_strassen_offline_oder_langsam(monkeypatch, fehler):
    def kaputt(url, timeout=None):
        raise fehler

    monkeypatch.setattr(plz.urllib.request, "urlopen", kaputt)
    assert strassen_vorschlaege("10115", "Inval") == []


def test_strassen_kaputte_antwort(monkeypatch):
    monkeypatch.setattr(plz.urllib.request, "urlopen", lambda url, timeout=None: FalscheAntwort(b"<html>Wartung</html>"))
    assert strassen_vorschlaege("10115", "Inval") == []


# ---------- Straßen: Schreibweisen (OpenPLZ kürzt deutsche Straßen auf „…str.“ ab) ----------

@pytest.mark.parametrize("eingabe, gesucht", [
    ("Invalidenstra", "Invalidenstr"),
    ("Invalidenstraß", "Invalidenstr"),
    ("Invalidenstraße", "Invalidenstr"),
    ("invalidenstrasse", "invalidenstr"),
    ("Kaufingerstraße 12", "Kaufingerstr"),       # Hausnummer weg
    ("Am Ring 5a", "Am Ring"),
    ("Zeil", "Zeil"),
])
def test_strassen_suche_wird_vereinheitlicht(anfragen, eingabe, gesucht):
    strassen_vorschlaege("10115", eingabe)
    assert f"name={gesucht.replace(' ', '+')}&" in anfragen[0][0] + "&"


def test_strassen_abkuerzung_wird_ausgeschrieben(monkeypatch):
    daten = [{"name": "Kaufingerstr."}, {"name": "Neue Str."}, {"name": "Kaufingertor-Passage"}]
    monkeypatch.setattr(plz.urllib.request, "urlopen",
                        lambda url, timeout=None: FalscheAntwort(json.dumps(daten).encode("utf-8")))
    assert strassen_vorschlaege("80331", "Kauf") == ["Kaufingerstraße", "Kaufingertor-Passage", "Neue Straße"]


def test_strassen_ohne_plz_keine_anfrage(anfragen):
    assert strassen_vorschlaege("", "Invalidenstr") == []
    assert strassen_vorschlaege("12", "Invalidenstr") == []
    assert anfragen == []
