import json
from datetime import date
from decimal import Decimal

import pytest

from zugferd.modell import Adresse, Firma, Kunde, Position, Rechnung, RechnungsFehler
from zugferd.stammdaten import (
    adress_abweichungen,
    aus_adressblock,
    datenordner,
    finde_kunde,
    lade_einstellungen,
    lade_firmen,
    lade_kunden,
    naechste_kundennummer,
    pruefe_firma,
    pruefe_kunde,
    pruefe_vor_erzeugung,
    speichere_einstellungen,
    speichere_firmen,
    speichere_kunden,
    uebernehme,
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
    assert any("Kundennummer" in m for m in pruefe_kunde(kunde(kundennummer=" ")))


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



# ---------- Excel-Adressblock gegen Stammdaten ----------

ADRESSBLOCK = ["Müller & Söhne GmbH", "Erika Mustermann", "Kundenstraße 15", "60311 Frankfurt am Main", "Deutschland"]


def test_adresse_passt():
    assert adress_abweichungen(ADRESSBLOCK, kunde()) == []


def test_reihenfolge_und_fehlender_ansprechpartner_egal():
    block = ["Müller & Söhne GmbH", "60311 Frankfurt am Main", "Kundenstraße 15"]
    assert adress_abweichungen(block, kunde()) == []


def test_gross_klein_und_leerzeichen_egal():
    block = ["  MÜLLER & SÖHNE GMBH ", "kundenstraße 15", "60311  Frankfurt am Main"]   # doppeltes Leerzeichen
    assert adress_abweichungen(block, kunde()) == []


def test_andere_strasse_wird_gemeldet():
    block = ["Müller & Söhne GmbH", "Neue Straße 3", "60311 Frankfurt am Main"]
    meldungen = adress_abweichungen(block, kunde())
    assert len(meldungen) == 1
    assert "Straße" in meldungen[0] and "Kundenstraße 15" in meldungen[0]


def test_andere_plz_und_name_werden_gemeldet():
    block = ["Müller GmbH", "Kundenstraße 15", "60313 Frankfurt am Main"]
    meldungen = adress_abweichungen(block, kunde())
    assert any("Name" in m for m in meldungen)
    assert any("PLZ" in m for m in meldungen)


def test_leerer_adressblock_gibt_keine_meldung():
    assert adress_abweichungen([], kunde()) == []



# ---------- Neuer Kunde aus dem Excel-Adressblock ----------

def test_aus_adressblock_vollstaendig():
    k = aus_adressblock(["Muster Kunde AG", "Erika Mustermann", "Kundenstraße 15", "60311 Frankfurt am Main", "Deutschland"])
    assert (k.name, k.ansprechpartner, k.kundennummer) == ("Muster Kunde AG", "Erika Mustermann", "")
    assert k.adresse == Adresse("Kundenstraße 15", "60311", "Frankfurt am Main", "DE")


def test_aus_adressblock_ohne_ansprechpartner_und_land():
    k = aus_adressblock(["Muster Kunde AG", "Kundenstraße 15", "60311 Frankfurt am Main"])
    assert (k.name, k.ansprechpartner) == ("Muster Kunde AG", "")
    assert k.adresse == Adresse("Kundenstraße 15", "60311", "Frankfurt am Main", "DE")


def test_aus_adressblock_ausland():
    k = aus_adressblock(["Swiss Client AG", "Bahnhofstrasse 1", "8001 Zürich", "Schweiz"])
    assert k.adresse == Adresse("Bahnhofstrasse 1", "8001", "Zürich", "CH")


def test_aus_adressblock_land_gross_klein_egal():
    assert aus_adressblock(["A", "Ring 1", "1010 Wien", " ÖSTERREICH "]).adresse.land == "AT"


def test_aus_adressblock_ohne_plz_zeile():
    k = aus_adressblock(["Irgendwer GmbH", "irgendwo"])
    assert k.name == "Irgendwer GmbH"
    assert k.adresse == Adresse("", "", "", "DE")       # nur der Name lässt sich sicher übernehmen


def test_aus_adressblock_leer():
    k = aus_adressblock([])
    assert k.name == "" and k.adresse == Adresse("", "", "", "DE")


# ---------- Gespeicherten Eintrag in die Liste übernehmen ----------

def test_uebernehme_neu_wird_angehaengt():
    alt = [kunde(), kunde(kundennummer="K-2")]
    neu = kunde(kundennummer="K-3")
    assert uebernehme(alt, neu) == [alt[0], alt[1], neu]
    assert len(alt) == 2                                   # Original bleibt unverändert


def test_uebernehme_bearbeitet_an_derselben_stelle():
    liste = [kunde(), kunde(kundennummer="K-2", name="Alt GmbH"), kunde(kundennummer="K-3")]
    geaendert = kunde(kundennummer="K-2", name="Neu GmbH")
    assert [k.name for k in uebernehme(liste, geaendert, alt=liste[1])] == [liste[0].name, "Neu GmbH", liste[2].name]


def test_uebernehme_kundennummer_darf_beim_bearbeiten_wechseln():
    liste = [kunde(kundennummer="K-1")]
    assert uebernehme(liste, kunde(kundennummer="K-9"), alt=liste[0])[0].kundennummer == "K-9"


def test_uebernehme_doppelte_kundennummer():
    liste = [kunde(kundennummer="K-1"), kunde(kundennummer="K-2")]
    with pytest.raises(RechnungsFehler, match="K-1"):
        uebernehme(liste, kunde(kundennummer="K-1"))                    # neu, aber Nummer vergeben
    with pytest.raises(RechnungsFehler, match="K-1"):
        uebernehme(liste, kunde(kundennummer="K-1"), alt=liste[1])      # K-2 umbenannt auf vergebene Nummer


def test_uebernehme_doppelter_firmenname():
    liste = [firma(name="A GmbH"), firma(name="B GmbH")]
    with pytest.raises(RechnungsFehler, match="A GmbH"):
        uebernehme(liste, firma(name="A GmbH"))
    assert uebernehme(liste, firma(name="A GmbH", web="neu"), alt=liste[0])[0].web == "neu"



# ---------- Vorschlag für die nächste Kundennummer ----------

@pytest.mark.parametrize("vorhanden, erwartet", [
    ([], "K-0001"),
    (["K-1001", "K-2"], "K-1002"),              # höchste Zahl + 1, Format des höchsten Eintrags
    (["K-0009"], "K-0010"),                     # führende Nullen bleiben
    (["10023", "9"], "10024"),
    (["Müller", "K-5"], "K-6"),                 # Nummern ohne Zahl werden übersprungen
    (["Müller"], "K-0001"),
])
def test_naechste_kundennummer(vorhanden, erwartet):
    assert naechste_kundennummer([kunde(kundennummer=n) for n in vorhanden]) == erwartet
