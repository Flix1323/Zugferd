from datetime import date
from decimal import Decimal

import pytest

from zugferd.berechnung import berechne, zeilenbetrag
from zugferd.modell import Adresse, Kunde, Position, Rechnung, RechnungsFehler, SteuerZeile

INLAND = Kunde("K1", "Muster Kunde AG", Adresse("Kundenstraße 15", "60311", "Frankfurt am Main"))
AUSLAND = Kunde("K2", "Swiss Client AG", Adresse("Bahnhofstrasse 1", "8001", "Zürich", "CH"),
                steuerfall="ausland_nicht_steuerbar")


def pos(menge: str, preis: str, satz: str) -> Position:
    return Position("X", Decimal(menge), "H87", Decimal(preis), Decimal(satz))


def rechnung(positionen: list[Position]) -> Rechnung:
    return Rechnung("RE-1", date(2026, 3, 5), date(2026, 3, 5), positionen)


# ---------- Zeilenbetrag ----------

def test_zeilenbetrag():
    assert zeilenbetrag(pos("3", "1000", "19")) == Decimal("3000.00")


def test_rundung_half_up():
    assert zeilenbetrag(pos("1", "0.125", "19")) == Decimal("0.13")   # kaufmännisch, nicht 0.12


# ---------- Inland ----------

def test_summen_wie_musterrechnung_e05():
    # offizielle Musterrechnung E05: 20 × 9,90 @ 19 %, 50 × 5,50 @ 7 %
    s = berechne(rechnung([pos("20", "9.90", "19"), pos("50", "5.50", "7")]), INLAND)
    assert s.steuerzeilen == [
        SteuerZeile("S", Decimal("7"), Decimal("275.00"), Decimal("19.25")),
        SteuerZeile("S", Decimal("19"), Decimal("198.00"), Decimal("37.62")),
    ]
    assert (s.netto, s.steuer, s.brutto) == (Decimal("473.00"), Decimal("56.87"), Decimal("529.87"))


def test_summen_der_excel_vorlage():
    s = berechne(rechnung([pos("3", "1000", "19"), pos("4", "1100", "19"),
                           pos("2", "60", "19"), pos("6", "53", "19")]), INLAND)
    assert (s.netto, s.steuer, s.brutto) == (Decimal("7838.00"), Decimal("1489.22"), Decimal("9327.22"))


def test_rabattzeile_mindert_steuer():
    s = berechne(rechnung([pos("20", "9.90", "19"), pos("-1", "50", "19")]), INLAND)
    assert s.steuerzeilen == [SteuerZeile("S", Decimal("19"), Decimal("148.00"), Decimal("28.12"))]


def test_null_prozent_bei_inland_ist_fehler():
    with pytest.raises(RechnungsFehler, match="0 %"):
        berechne(rechnung([pos("1", "100", "0")]), INLAND)


def test_negative_gesamtsumme_ist_fehler():
    with pytest.raises(RechnungsFehler, match="Gutschrift"):
        berechne(rechnung([pos("-1", "50", "19")]), INLAND)


# ---------- Ausland (nicht steuerbar) ----------

def test_ausland_eine_steuerzeile_o():
    s = berechne(rechnung([pos("2", "50", "0"), pos("1", "25.50", "0")]), AUSLAND)
    assert s.steuerzeilen == [SteuerZeile("O", None, Decimal("125.50"), Decimal("0.00"))]
    assert (s.netto, s.steuer, s.brutto) == (Decimal("125.50"), Decimal("0.00"), Decimal("125.50"))


def test_ausland_nur_null_prozent():
    with pytest.raises(RechnungsFehler, match="0 %"):
        berechne(rechnung([pos("1", "100", "19")]), AUSLAND)
