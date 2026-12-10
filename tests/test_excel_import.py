from datetime import date
from decimal import Decimal

from hilfen import fuelle_vorlage
from zugferd.excel_import import lese_rechnung
from zugferd.modell import Position


def test_liest_kopf_und_positionen_der_vorlage(tmp_path):
    r = lese_rechnung(fuelle_vorlage(tmp_path / "r.xlsx"))
    assert r.nummer == "RE-2026-001"
    assert r.datum == date(2026, 3, 5)
    assert r.leistungsdatum == date(2026, 3, 5)
    assert [p.bezeichnung for p in r.positionen] == [f"Testprodukt {i}" for i in (1, 2, 3, 4)]
    assert r.positionen[0] == Position("Testprodukt 1", Decimal("3"), "H87", Decimal("1000"), Decimal("19"))
    assert r.adressblock[0] == "Muster Kunde AG"
