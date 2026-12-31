from datetime import date
from pathlib import Path
from decimal import Decimal

import openpyxl
import pytest

from hilfen import fuelle_vorlage
from zugferd.excel_import import lese_absender, lese_rechnung
from zugferd.modell import Position, RechnungsFehler


def lies(tmp_path, kopf=None, positionen=None):
    return lese_rechnung(fuelle_vorlage(tmp_path / "r.xlsx", kopf, positionen))


# ---------- Kopfdaten ----------

def test_liest_kopf_und_positionen_der_vorlage(tmp_path):
    r = lies(tmp_path)
    assert r.nummer == "RE-2026-001"
    assert r.rechnungsdatum == date(2026, 3, 5)
    assert r.leistungsdatum == date(2026, 3, 5)
    assert [p.bezeichnung for p in r.positionen] == [f"Testprodukt {i}" for i in (1, 2, 3, 4)]
    assert r.positionen[0] == Position("Testprodukt 1", Decimal("3"), "H87", Decimal("1000"), Decimal("19"))
    assert r.adressblock == ["Muster Kunde AG", "Erika Mustermann", "Kundenstraße 15",
                             "60311 Frankfurt am Main", "Deutschland"]


def test_optionale_felder_leer_sind_none(tmp_path):
    r = lies(tmp_path)
    assert (r.bestellnummer, r.projekt, r.kunden_ust_id) == (None, None, None)


def test_optionale_felder_als_text(tmp_path):
    r = lies(tmp_path, {"bestellung": 4711, "projekt": "Umbau", "ust_id": "DE123456789"})
    assert (r.bestellnummer, r.projekt, r.kunden_ust_id) == ("4711", "Umbau", "DE123456789")


def test_rechnungsnummer_als_zahl_wird_text(tmp_path):
    assert lies(tmp_path, {"nummer": 12345}).nummer == "12345"


def test_datum_als_text(tmp_path):
    assert lies(tmp_path, {"datum": "05.03.2026"}).rechnungsdatum == date(2026, 3, 5)


def test_fehlende_rechnungsnummer(tmp_path):
    with pytest.raises(RechnungsFehler, match="Rechnungsnummer"):
        lies(tmp_path, {"nummer": None})


def test_fehlendes_rechnungsdatum(tmp_path):
    with pytest.raises(RechnungsFehler, match="Rechnungsdatum"):
        lies(tmp_path, {"datum": None})


def test_zeitraum_als_leistungsdatum(tmp_path):
    with pytest.raises(RechnungsFehler, match="Leistungsdatum"):
        lies(tmp_path, {"leistungsdatum": "01.10.–31.10.2026"})


# ---------- Positionen ----------

def test_zahlen_als_text_mit_komma(tmp_path):
    r = lies(tmp_path, positionen=[("Beratung", "1.000,50", "Std.", "100", "19 %")])
    assert r.positionen == [Position("Beratung", Decimal("1000.50"), "HUR", Decimal("100"), Decimal("19"))]


def test_unbekannte_einheit(tmp_path):
    with pytest.raises(RechnungsFehler) as fehler:
        lies(tmp_path, positionen=[("X", 1, "Pkt.", 10, 19)])
    assert "Pkt." in str(fehler.value) and "einheiten.json" in str(fehler.value)


def test_negativer_preis_wird_umgedreht(tmp_path):
    p = lies(tmp_path, positionen=[("Rabatt", 1, "Stk.", -50, 19)]).positionen[0]
    assert (p.menge, p.preis) == (Decimal("-1"), Decimal("50"))


def test_negative_menge_bleibt(tmp_path):
    p = lies(tmp_path, positionen=[("Rabatt", -3, "Stk.", 10, 19)]).positionen[0]
    assert (p.menge, p.preis) == (Decimal("-3"), Decimal("10"))


def test_menge_und_preis_negativ(tmp_path):
    with pytest.raises(RechnungsFehler, match="Tippfehler"):
        lies(tmp_path, positionen=[("X", -1, "Stk.", -10, 19)])


def test_leerzeile_zwischen_positionen_wird_uebersprungen(tmp_path):
    leer = (None, None, None, None, None)
    r = lies(tmp_path, positionen=[("A", 1, "Stk.", 10, 19), leer, ("B", 1, "Stk.", 10, 19)])
    assert [p.bezeichnung for p in r.positionen] == ["A", "B"]


def test_halb_gefuellte_zeile_ist_fehler(tmp_path):
    with pytest.raises(RechnungsFehler, match="Menge"):
        lies(tmp_path, positionen=[("A", None, "Stk.", 10, 19)])


def test_fehlende_bezeichnung_ist_fehler(tmp_path):
    with pytest.raises(RechnungsFehler, match="Artikelbezeichnung"):
        lies(tmp_path, positionen=[(None, 2, "Stk.", 10, 19)])


def test_kopfzeile_mit_anderen_ueberschriften(tmp_path):
    pfad = fuelle_vorlage(tmp_path / "r.xlsx")
    wb = openpyxl.load_workbook(pfad)
    ws = wb.active
    ws["A15"], ws["B15"], ws["C15"], ws["D15"], ws["F15"] = "Beschreibung", "Anzahl", "ME", "Einzelpreis", "MwSt %"
    wb.save(pfad)
    assert len(lese_rechnung(pfad).positionen) == 4


def test_fehlendes_tabellenende(tmp_path):
    pfad = fuelle_vorlage(tmp_path / "r.xlsx")
    wb = openpyxl.load_workbook(pfad)
    ws = wb.active
    for zeile in range(21, 40):  # alles unter den Positionen leeren → kein Endwort mehr
        for spalte in "ABCDEFG":
            ws[f"{spalte}{zeile}"] = None
    wb.save(pfad)
    with pytest.raises(RechnungsFehler, match="Ende der Positionstabelle"):
        lese_rechnung(pfad)


def test_formel_ohne_gespeicherten_wert(tmp_path):
    # Von openpyxl gespeicherte Formeln haben keinen berechneten Wert → klare Meldung statt Absturz
    with pytest.raises(RechnungsFehler, match="Menge"):
        lies(tmp_path, positionen=[("X", "=2*3", "Stk.", 10, 19)])


# ---------- Datei ----------

def test_datei_gesperrt(tmp_path, monkeypatch):
    pfad = fuelle_vorlage(tmp_path / "r.xlsx")

    def gesperrt(*args, **kwargs):
        raise PermissionError("locked")

    monkeypatch.setattr(openpyxl, "load_workbook", gesperrt)
    with pytest.raises(RechnungsFehler, match="geöffnet"):
        lese_rechnung(pfad)


def test_datei_fehlt(tmp_path):
    with pytest.raises(RechnungsFehler, match="nicht gefunden"):
        lese_rechnung(tmp_path / "gibt_es_nicht.xlsx")


def test_keine_excel_datei(tmp_path):
    pfad = tmp_path / "kaputt.xlsx"
    pfad.write_text("das ist keine Excel-Datei")
    with pytest.raises(RechnungsFehler, match="keine gültige Excel-Datei"):
        lese_rechnung(pfad)



# ---------- Eigene Firma aus der Excel (für den ersten Start) ----------

def test_absender_aus_vorlage():
    f = lese_absender(Path("beispieldaten/rechnung_vorlage.xlsx"))
    assert f.name == "Beispiel Handels GmbH"
    assert (f.adresse.strasse, f.adresse.plz, f.adresse.ort, f.adresse.land) == ("Beispielweg 1", "12345", "Beispielstadt", "DE")
    assert f.handelsregister.startswith("HRB 12345") and "Amtsgericht Beispielstadt" in f.handelsregister
    assert (f.telefon, f.email, f.web) == ("01234 567890", "info@beispiel.invalid", "www.beispiel.invalid")
    assert f.zahlungsbedingungen.startswith("Bitte überweisen Sie den Endbetrag innerhalb von 10 Tagen")
    assert f.zahlungsziel_tage == 10
    assert (f.iban, f.ust_id, f.steuernummer) == ("", None, None)     # in der Vorlage leer


def test_absender_bankdaten_rechts_neben_stichwort(tmp_path):
    pfad = fuelle_vorlage(tmp_path / "r.xlsx")
    wb = openpyxl.load_workbook(pfad)
    ws = wb.active
    ws["D33"], ws["F33"] = "DE02 1203 0000 0000 2020 51", "DE136695976"          # IBAN:, USt. ID Nr.:
    ws["B34"], ws["D34"], ws["F34"] = "Beispielbank", "BYLADEM1001", "201/113/40209"   # Bankname:, BIC:, Steuernummer:
    wb.save(pfad)
    f = lese_absender(pfad)
    assert (f.iban, f.ust_id, f.bankname, f.bic, f.steuernummer) == (
        "DE02 1203 0000 0000 2020 51", "DE136695976", "Beispielbank", "BYLADEM1001", "201/113/40209")


def test_absender_ohne_angaben_gibt_leere_firma(tmp_path):
    pfad = tmp_path / "leer.xlsx"
    wb = openpyxl.Workbook()
    wb.active["A1"] = "irgendwas"
    wb.save(pfad)
    f = lese_absender(pfad)
    assert f.name == "" and f.adresse.plz == "" and f.zahlungsziel_tage == 14


def test_absender_kaputte_datei(tmp_path):
    pfad = tmp_path / "kaputt.xlsx"
    pfad.write_text("keine Excel")
    with pytest.raises(RechnungsFehler, match="keine gültige Excel-Datei"):
        lese_absender(pfad)
