import json
from datetime import date
from decimal import Decimal

from zugferd.modell import Adresse, Firma, Kunde, Position, Rechnung
from zugferd.stammdaten import (
    datenordner,
    finde_kunde,
    lade_einstellungen,
    lade_firmen,
    lade_kunden,
    pruefe_firma,
    pruefe_kunde,
    pruefe_vor_erzeugung,
    speichere_einstellungen,
    speichere_firmen,
    speichere_kunden,
)

GUELTIGE_IBAN = "DE02120300000000202051"   # offizielle Test-IBAN
GUELTIGE_UST_ID = "DE136695976"            # aus der FeRD-Musterrechnung E05


def firma(**aenderungen) -> Firma:
    werte = dict(name="Beispiel Handels GmbH", adresse=Adresse("Beispielweg 1", "12345", "Beispielstadt"),
                 iban=GUELTIGE_IBAN, ust_id=GUELTIGE_UST_ID)
    werte.update(aenderungen)
    return Firma(**werte)


def kunde(**aenderungen) -> Kunde:
    werte = dict(kundennummer="K-1001", name="Müller & Söhne GmbH",
                 adresse=Adresse("Kundenstraße 15", "60311", "Frankfurt am Main"))
    werte.update(aenderungen)
    return Kunde(**werte)


# ---------- Speicherort ----------

def test_datenordner_wird_angelegt(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))       # macOS/Linux: ~/.zugferd
    monkeypatch.setenv("APPDATA", str(tmp_path))    # Windows: %APPDATA%\ZUGFeRD
    ordner = datenordner()
    assert ordner.is_dir()
    assert ordner.parent == tmp_path


# ---------- Laden & Speichern ----------

def test_kunden_rundreise(tmp_path):
    kunden = [kunde(), kunde(kundennummer="K-2", name="Swiss Client AG",
                             adresse=Adresse("Bahnhofstrasse 1", "8001", "Zürich", "CH"),
                             steuerfall="ausland_nicht_steuerbar")]
    speichere_kunden(tmp_path, kunden)
    assert lade_kunden(tmp_path) == kunden


def test_firmen_rundreise(tmp_path):
    firmen = [firma(handelsregister="HRB 12345", zahlungsziel_tage=30)]
    speichere_firmen(tmp_path, firmen)
    assert lade_firmen(tmp_path) == firmen


def test_fehlende_datei_ist_leere_liste(tmp_path):
    assert lade_firmen(tmp_path) == []
    assert lade_kunden(tmp_path) == []
    assert lade_einstellungen(tmp_path) == {}


def test_umlaute_bleiben_lesbar(tmp_path):
    speichere_kunden(tmp_path, [kunde()])
    text = (tmp_path / "kunden.json").read_text(encoding="utf-8")
    assert "Müller & Söhne GmbH" in text            # nicht "Müller"
    assert json.loads(text)[0]["adresse"]["ort"] == "Frankfurt am Main"


def test_einstellungen_rundreise(tmp_path):
    speichere_einstellungen(tmp_path, {"gemerkte_firma": "Beispiel Handels GmbH", "archivordner": "/tmp/archiv"})
    assert lade_einstellungen(tmp_path)["gemerkte_firma"] == "Beispiel Handels GmbH"


# ---------- Kunde finden ----------

def test_finde_kunde_ignoriert_gross_klein_und_leerzeichen():
    kunden = [kunde(name="Muster Kunde AG"), kunde(name="Andere GmbH")]
    assert finde_kunde(kunden, "  muster kunde ag ").name == "Muster Kunde AG"
    assert finde_kunde(kunden, "Unbekannt AG") is None


# ---------- Prüfen ----------

def test_gueltige_firma_hat_keine_meldungen():
    assert pruefe_firma(firma()) == []


def test_iban_pruefsumme():
    meldungen = pruefe_firma(firma(iban="DE02120300000000202052"))   # letzte Ziffer falsch
    assert any("IBAN" in m for m in meldungen)


def test_iban_mit_leerzeichen_ist_gueltig():
    assert pruefe_firma(firma(iban="DE02 1203 0000 0000 2020 51")) == []


def test_ungueltige_ust_id():
    assert any("USt-ID" in m for m in pruefe_firma(firma(ust_id="DE136695977")))


def test_firma_braucht_ustid_oder_steuernummer():
    assert any("Steuernummer" in m for m in pruefe_firma(firma(ust_id=None)))
    assert pruefe_firma(firma(ust_id=None, steuernummer="201/113/40209")) == []


def test_handelsregister_pflicht_bei_auslandskunden():
    assert pruefe_firma(firma(), hat_auslandskunden=False) == []
    assert any("Handelsregister" in m for m in pruefe_firma(firma(), hat_auslandskunden=True))


def test_pflichtfelder_firma():
    meldungen = pruefe_firma(firma(name="", adresse=Adresse("", "", "")))
    for feld in ("Name", "Straße", "PLZ", "Ort"):
        assert any(feld in m for m in meldungen), feld


def test_gueltiger_kunde_hat_keine_meldungen():
    assert pruefe_kunde(kunde()) == []


def test_kunde_pflichtfelder_und_steuerfall():
    assert any("Name" in m for m in pruefe_kunde(kunde(name=" ")))
    assert any("Steuerfall" in m for m in pruefe_kunde(kunde(steuerfall="irgendwas")))
    assert any("USt-ID" in m for m in pruefe_kunde(kunde(ust_id="DE000")))


def test_auslandskunde_mit_schweizer_uid_ist_gueltig():
    swiss = kunde(adresse=Adresse("Bahnhofstrasse 1", "8001", "Zürich", "CH"),
                  ust_id="CHE-109.187.365 MWST", steuerfall="ausland_nicht_steuerbar")
    assert pruefe_kunde(swiss) == []


# ---------- Prüfung direkt vor dem Erzeugen ----------

def rechnung(**aenderungen) -> Rechnung:
    werte = dict(nummer="RE-1", rechnungsdatum=date(2026, 3, 5), leistungsdatum=date(2026, 3, 5),
                 positionen=[Position("X", Decimal("1"), "H87", Decimal("10"), Decimal("19"))])
    werte.update(aenderungen)
    return Rechnung(**werte)


def test_vor_erzeugung_ohne_befund():
    assert pruefe_vor_erzeugung(rechnung(), kunde(), firma()) == []


def test_vor_erzeugung_handelsregister_nur_bei_auslandskunde():
    swiss = kunde(adresse=Adresse("Bahnhofstrasse 1", "8001", "Zürich", "CH"), steuerfall="ausland_nicht_steuerbar")
    assert pruefe_vor_erzeugung(rechnung(), kunde(), firma()) == []
    assert any("Handelsregister" in m for m in pruefe_vor_erzeugung(rechnung(), swiss, firma()))


def test_vor_erzeugung_prueft_ust_id_aus_excel():
    meldungen = pruefe_vor_erzeugung(rechnung(kunden_ust_id="DE136695977"), kunde(), firma())
    assert any("Excel" in m and "DE136695977" in m for m in meldungen)


def test_vor_erzeugung_sammelt_alle_meldungen():
    meldungen = pruefe_vor_erzeugung(rechnung(), kunde(name=""), firma(iban="DE00", adresse=Adresse("x", "1", "")))
    for stichwort in ("IBAN", "Ort", "Name"):
        assert any(stichwort in m for m in meldungen), stichwort
