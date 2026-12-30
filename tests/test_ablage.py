import hashlib
import os
import subprocess
from datetime import date
from decimal import Decimal

import pytest

import zugferd.ablage as ablage
from zugferd.ablage import archiviere, dateiname, drucke, oeffne, speichere
from zugferd.modell import Adresse, Kunde, Position, Rechnung, RechnungsFehler, Summen

KUNDE = Kunde("K-1001", "Muster Kunde AG", Adresse("Kundenstraße 15", "60311", "Frankfurt am Main"))
SUMMEN = Summen(Decimal("100.00"), Decimal("19.00"), Decimal("119.00"), [])
PDF = b"%PDF-1.7 Testinhalt"


def rechnung(nummer="RE-2026-001", datum=date(2026, 3, 5)) -> Rechnung:
    return Rechnung(nummer, datum, datum, [Position("X", Decimal("1"), "H87", Decimal("100"), Decimal("19"))])


def csv_zeilen(ordner):
    return (ordner / "archiv.csv").read_text(encoding="utf-8-sig").splitlines()


# ---------- Dateiname ----------

def test_dateiname_einfach():
    assert dateiname(rechnung(), KUNDE) == "RE-2026-001_Muster-Kunde-AG.pdf"


def test_dateiname_ohne_verbotene_zeichen():
    k = Kunde("K-2", "Müller & Söhne: GmbH", KUNDE.adresse)
    assert dateiname(rechnung("RE/2026/042"), k) == "RE-2026-042_Müller-&-Söhne--GmbH.pdf"


def test_dateiname_ergaenzt_re_nur_wenn_noetig():
    assert dateiname(rechnung("2026-042"), KUNDE).startswith("RE-2026-042_")
    assert dateiname(rechnung("re-7"), KUNDE).startswith("re-7_")


@pytest.mark.parametrize("zeichen", list('\\/:*?"<>|'))
def test_dateiname_jedes_verbotene_zeichen(zeichen):
    name = dateiname(rechnung(f"RE{zeichen}1"), KUNDE)
    assert zeichen not in name


# ---------- Speichern ----------

def test_speichere_schreibt_datei(tmp_path):
    ziel = tmp_path / "rechnung.pdf"
    speichere(PDF, ziel)
    assert ziel.read_bytes() == PDF


def test_speichere_gesperrte_datei_gibt_rechnungsfehler(tmp_path):
    ziel = tmp_path / "rechnung.pdf"
    ziel.write_bytes(b"alt")
    ziel.chmod(0o444)                                  # wie eine in Acrobat geöffnete Datei unter Windows
    with pytest.raises(RechnungsFehler, match="rechnung.pdf"):
        speichere(PDF, ziel)


# ---------- Archiv ----------

def test_archivieren_legt_jahresordner_und_csv_an(tmp_path):
    p = archiviere(PDF, rechnung(), KUNDE, SUMMEN, tmp_path)
    assert p == tmp_path / "2026" / "RE-2026-001_Muster-Kunde-AG.pdf"
    assert p.read_bytes() == PDF
    kopf, zeile = csv_zeilen(tmp_path)
    assert kopf == "rechnungsnummer;rechnungsdatum;kunde;brutto;archiviert_am;sha256"
    felder = zeile.split(";")
    assert felder[:4] == ["RE-2026-001", "2026-03-05", "Muster Kunde AG", "119.00"]
    assert felder[5] == hashlib.sha256(PDF).hexdigest()


def test_archivierte_datei_ist_schreibgeschuetzt(tmp_path):
    p = archiviere(PDF, rechnung(), KUNDE, SUMMEN, tmp_path)
    assert not os.access(p, os.W_OK)


def test_doppelte_nummer_wird_abgelehnt(tmp_path):
    archiviere(PDF, rechnung(), KUNDE, SUMMEN, tmp_path)
    vorher = (tmp_path / "archiv.csv").read_bytes()
    with pytest.raises(RechnungsFehler, match="bereits archiviert"):
        archiviere(b"%PDF andere", rechnung(), KUNDE, SUMMEN, tmp_path)
    assert (tmp_path / "archiv.csv").read_bytes() == vorher
    assert (tmp_path / "2026" / "RE-2026-001_Muster-Kunde-AG.pdf").read_bytes() == PDF


def test_mehrere_rechnungen_eine_csv_mit_einem_bom(tmp_path):
    archiviere(PDF, rechnung("RE-1"), KUNDE, SUMMEN, tmp_path)
    archiviere(PDF, rechnung("RE-2", date(2027, 1, 2)), KUNDE, SUMMEN, tmp_path)
    roh = (tmp_path / "archiv.csv").read_bytes()
    assert roh.startswith("﻿".encode("utf-8"))           # BOM, damit Excel die Umlaute erkennt …
    assert roh.count("﻿".encode("utf-8")) == 1           # … aber nur einmal ganz am Anfang
    assert [z.split(";")[0] for z in csv_zeilen(tmp_path)[1:]] == ["RE-1", "RE-2"]
    assert (tmp_path / "2027" / "RE-2_Muster-Kunde-AG.pdf").exists()


def test_vorhandene_datei_wird_nie_ueberschrieben(tmp_path):
    ziel = tmp_path / "2026" / "RE-2026-001_Muster-Kunde-AG.pdf"
    ziel.parent.mkdir()
    ziel.write_bytes(b"von Hand abgelegt")
    with pytest.raises(RechnungsFehler):
        archiviere(PDF, rechnung(), KUNDE, SUMMEN, tmp_path)
    assert ziel.read_bytes() == b"von Hand abgelegt"
    assert not (tmp_path / "archiv.csv").exists()


def test_umlaute_in_csv(tmp_path):
    k = Kunde("K-3", "Bäckerei Größe", KUNDE.adresse)
    archiviere(PDF, rechnung(), k, SUMMEN, tmp_path)
    assert "Bäckerei Größe" in csv_zeilen(tmp_path)[1]


# ---------- Drucken ----------

def test_drucken_unter_macos_und_linux_mit_lp(tmp_path, monkeypatch):
    aufrufe = []
    monkeypatch.setattr(ablage.sys, "platform", "darwin")
    monkeypatch.setattr(ablage.subprocess, "run", lambda befehl, **kw: aufrufe.append(befehl))
    drucke(tmp_path / "r.pdf")
    assert aufrufe == [["lp", str(tmp_path / "r.pdf")]]


def test_drucken_unter_windows_mit_startfile(tmp_path, monkeypatch):
    aufrufe = []
    monkeypatch.setattr(ablage.sys, "platform", "win32")
    monkeypatch.setattr(ablage.os, "startfile", lambda pfad, aktion: aufrufe.append((pfad, aktion)), raising=False)
    drucke(tmp_path / "r.pdf")
    assert aufrufe == [(tmp_path / "r.pdf", "print")]


def test_drucken_fehlgeschlagen_gibt_rechnungsfehler(tmp_path, monkeypatch):
    def kein_drucker(befehl, **kw):
        raise subprocess.CalledProcessError(1, befehl)

    monkeypatch.setattr(ablage.sys, "platform", "linux")
    monkeypatch.setattr(ablage.subprocess, "run", kein_drucker)
    with pytest.raises(RechnungsFehler, match="Drucken"):
        drucke(tmp_path / "r.pdf")


# ---------- Vorschau (im Standard-PDF-Programm öffnen) ----------

@pytest.mark.parametrize("plattform, programm", [("darwin", "open"), ("linux", "xdg-open")])
def test_oeffnen_unter_macos_und_linux(tmp_path, monkeypatch, plattform, programm):
    aufrufe = []
    monkeypatch.setattr(ablage.sys, "platform", plattform)
    monkeypatch.setattr(ablage.subprocess, "run", lambda befehl, **kw: aufrufe.append(befehl))
    oeffne(tmp_path / "r.pdf")
    assert aufrufe == [[programm, str(tmp_path / "r.pdf")]]


def test_oeffnen_unter_windows_mit_startfile(tmp_path, monkeypatch):
    aufrufe = []
    monkeypatch.setattr(ablage.sys, "platform", "win32")
    monkeypatch.setattr(ablage.os, "startfile", lambda *args: aufrufe.append(args), raising=False)
    oeffne(tmp_path / "r.pdf")
    assert aufrufe == [(tmp_path / "r.pdf",)]          # ohne "print" → öffnen statt drucken


def test_oeffnen_fehlgeschlagen_gibt_rechnungsfehler(tmp_path, monkeypatch):
    def kein_programm(befehl, **kw):
        raise FileNotFoundError(befehl[0])

    monkeypatch.setattr(ablage.sys, "platform", "linux")
    monkeypatch.setattr(ablage.subprocess, "run", kein_programm)
    with pytest.raises(RechnungsFehler, match="öffnen"):
        oeffne(tmp_path / "r.pdf")
