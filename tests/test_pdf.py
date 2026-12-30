from decimal import Decimal
from io import BytesIO

import facturx
import pytest
from pypdf import PdfReader

from hilfen import fuelle_vorlage
from zugferd.erzeugen import _euro, _zahl, baue_pdf, erzeuge, main
from zugferd.modell import Adresse, Firma, Kunde, RechnungsFehler
from zugferd.stammdaten import speichere_firmen, speichere_kunden

FIRMA = Firma("Beispiel Handels GmbH", Adresse("Beispielweg 1", "12345", "Beispielstadt"),
              iban="DE02 1203 0000 0000 2020 51", bankname="Beispielbank", bic="BYLADEM1001",
              ust_id="DE136695976", handelsregister="HRB 12345", geschaeftsfuehrer="Max Beispiel",
              zahlungsbedingungen="Zahlbar innerhalb von 14 Tagen ohne Abzug.")
INLAND = Kunde("K-1001", "Muster Kunde AG", Adresse("Kundenstraße 15", "60311", "Frankfurt am Main"),
               ansprechpartner="Erika Mustermann")
AUSLAND = Kunde("K-2", "Swiss Client AG", Adresse("Bahnhofstrasse 1", "8001", "Zürich", "CH"),
                steuerfall="ausland_nicht_steuerbar")


def seiten(pdf: bytes) -> list[str]:
    """Text jeder Seite, so wie ihn ein PDF-Programm beim Kopieren liefern würde."""
    return [seite.extract_text() for seite in PdfReader(BytesIO(pdf)).pages]


@pytest.fixture
def inland_pdf(tmp_path) -> bytes:
    _, _, pdf = erzeuge(fuelle_vorlage(tmp_path / "r.xlsx"), INLAND, FIRMA)
    return pdf


# ---------- Zahlen deutsch formatieren ----------

@pytest.mark.parametrize("betrag, erwartet", [
    ("0.5", "0,50"), ("9327.22", "9.327,22"), ("1234567.8", "1.234.567,80"), ("-50", "-50,00"),
])
def test_euro(betrag, erwartet):
    assert _euro(Decimal(betrag)) == erwartet


@pytest.mark.parametrize("wert, erwartet", [
    ("3", "3"), ("19.00", "19"), ("7.5", "7,5"), ("1000.50", "1.000,5"), ("-1", "-1"),
])
def test_zahl_ohne_unnoetige_nullen(wert, erwartet):
    assert _zahl(Decimal(wert)) == erwartet


# ---------- ZUGFeRD-Datei ----------

def test_erzeugte_pdf_enthaelt_factur_x_xml(inland_pdf):
    name, xml = facturx.get_xml_from_pdf(inland_pdf, check_xsd=True)
    assert name == "factur-x.xml"
    assert b"9327.22" in xml


def test_erzeuge_gibt_rechnung_und_summen_zurueck(tmp_path):
    r, s, _ = erzeuge(fuelle_vorlage(tmp_path / "r.xlsx"), INLAND, FIRMA)
    assert r.nummer == "RE-2026-001"
    assert s.brutto == Decimal("9327.22")


def test_fehler_aus_der_berechnung_kommt_durch(tmp_path):
    with pytest.raises(RechnungsFehler, match="0 %"):
        erzeuge(fuelle_vorlage(tmp_path / "r.xlsx"), AUSLAND, FIRMA)   # Vorlage hat 19 %


def test_baue_pdf_liefert_pdf_bytes(tmp_path):
    from zugferd.berechnung import berechne
    from zugferd.excel_import import lese_rechnung
    r = lese_rechnung(fuelle_vorlage(tmp_path / "r.xlsx"))
    pdf = baue_pdf(r, INLAND, FIRMA, berechne(r, INLAND))
    assert isinstance(pdf, bytes)
    assert pdf.startswith(b"%PDF")


# ---------- Sichtbare Rechnung ----------

def test_kopf_und_empfaenger(inland_pdf):
    text = seiten(inland_pdf)[0]
    for erwartet in ("Beispiel Handels GmbH", "Muster Kunde AG", "Erika Mustermann", "Kundenstraße 15",
                     "60311 Frankfurt am Main", "Rechnung", "RE-2026-001", "05.03.2026", "Alle Beträge in EUR"):
        assert erwartet in text, erwartet


def test_tabelle_und_einheit_lesbar(inland_pdf):
    text = seiten(inland_pdf)[0]
    for erwartet in ("Artikelbezeichnung", "Testprodukt 1", "1.000,00", "3.000,00", "Stk."):
        assert erwartet in text, erwartet
    assert "H87" not in text            # UN/ECE-Code nur in der XML, auf Papier „Stk.“


def test_summen(inland_pdf):
    text = seiten(inland_pdf)[0]
    assert "7.838,00" in text
    assert "19 %" in text and "1.489,22" in text
    assert "9.327,22" in text


def test_zahlung_bank_und_fuss(inland_pdf):
    text = seiten(inland_pdf)[0]
    for erwartet in ("Zahlbar innerhalb von 14 Tagen ohne Abzug.", "19.03.2026", "Referenz: RE-2026-001",
                     "DE02 1203 0000 0000 2020 51", "Beispielbank", "DE136695976", "HRB 12345", "Max Beispiel",
                     "Seite 1 / 1"):
        assert erwartet in text, erwartet


def test_ausland_nicht_steuerbar(tmp_path):
    xlsx = fuelle_vorlage(tmp_path / "r.xlsx", positionen=[("Beratung", 2, "Std.", 50, 0), ("Reise", 1, "psch", 25.5, 0)])
    _, _, pdf = erzeuge(xlsx, AUSLAND, FIRMA)
    text = seiten(pdf)[0]
    assert "nicht steuerbar" in text
    assert "Nicht im Inland steuerbare Leistung." in text
    assert "zzgl. Umsatzsteuer" not in text
    assert "125,50" in text
    assert "Schweiz" in text                    # Ländername statt ISO-Code „CH“ in der Anschrift


def test_viele_positionen_mehrseitig(tmp_path):
    positionen = [(f"Position {i}", 1, "Stk.", 10, 19) for i in range(1, 61)]
    _, _, pdf = erzeuge(fuelle_vorlage(tmp_path / "r.xlsx", positionen=positionen), INLAND, FIRMA)
    texte = seiten(pdf)
    mit_positionen = [t for t in texte if "Position " in t]
    assert len(mit_positionen) > 1
    assert all("Artikelbezeichnung" in t for t in mit_positionen)   # Tabellenkopf auf jeder Folgeseite
    assert f"Seite 1 / {len(texte)}" in texte[0]
    alles = "\n".join(texte)
    assert "Position 60" in alles and "714,00" in alles


# ---------- Kommandozeile ----------

@pytest.fixture
def stammdaten(tmp_path, monkeypatch):
    speichere_firmen(tmp_path, [FIRMA])
    speichere_kunden(tmp_path, [INLAND])
    monkeypatch.setattr("zugferd.erzeugen.datenordner", lambda: tmp_path)
    return tmp_path


def test_kommandozeile_schreibt_pdf(stammdaten, capsys):
    ausgabe = stammdaten / "out.pdf"
    main([str(fuelle_vorlage(stammdaten / "r.xlsx")), "K-1001", str(ausgabe)])
    assert facturx.get_xml_from_pdf(ausgabe.read_bytes(), check_xsd=True)[0] == "factur-x.xml"
    assert "9.327,22" in capsys.readouterr().out


def test_kommandozeile_unbekannter_kunde(stammdaten):
    with pytest.raises(SystemExit, match="K-999"):
        main([str(fuelle_vorlage(stammdaten / "r.xlsx")), "K-999", str(stammdaten / "out.pdf")])


def test_kommandozeile_rechnungsfehler_ohne_traceback(stammdaten):
    kaputt = stammdaten / "kaputt.xlsx"
    kaputt.write_text("keine Excel-Datei")
    with pytest.raises(SystemExit, match="keine gültige Excel-Datei"):
        main([str(kaputt), "K-1001", str(stammdaten / "out.pdf")])


# ---------- Prüfung vorher & Gegenprobe ----------

def test_erzeuge_prueft_stammdaten_vorher(tmp_path):
    kaputt = Firma("Beispiel Handels GmbH", Adresse("Beispielweg 1", "12345", ""), iban="DE02120300000000202052",
                   ust_id="DE136695976")
    with pytest.raises(RechnungsFehler) as fehler:
        erzeuge(fuelle_vorlage(tmp_path / "r.xlsx"), INLAND, kaputt)
    assert "IBAN" in str(fehler.value) and "Ort" in str(fehler.value)   # alle Meldungen auf einmal


def test_gegenprobe_erkennt_abweichende_xml(tmp_path, monkeypatch):
    import dataclasses
    import zugferd.erzeugen as erzeugen

    echte_baue_xml = erzeugen.baue_xml
    monkeypatch.setattr(erzeugen, "baue_xml",
                        lambda r, k, f, s: echte_baue_xml(dataclasses.replace(r, nummer="FALSCH"), k, f, s))
    with pytest.raises(RechnungsFehler, match="Rechnungsnummer"):
        erzeuge(fuelle_vorlage(tmp_path / "r.xlsx"), INLAND, FIRMA)


def test_kommandozeile_mit_eigenem_stammdaten_ordner(tmp_path, monkeypatch):
    monkeypatch.setattr("zugferd.erzeugen.datenordner", lambda: pytest.fail("Standardordner benutzt"))
    ordner = tmp_path / "meine_daten"
    ordner.mkdir()
    speichere_firmen(ordner, [FIRMA])
    speichere_kunden(ordner, [INLAND])
    ausgabe = tmp_path / "out.pdf"
    main([str(fuelle_vorlage(tmp_path / "r.xlsx")), "K-1001", str(ausgabe), "--stammdaten", str(ordner)])
    assert ausgabe.exists()
