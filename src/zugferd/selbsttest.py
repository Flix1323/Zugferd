"""Selbsttest der fertig gepackten .exe: erzeugt eine Rechnung ohne Fenster und prüft alle Datendateien.

    ZUGFeRD-Rechnung.exe --selbsttest     → Exitcode 0 = alles da, 1 = Fehler (Details in selbsttest.txt)
"""
import sys
import traceback
from datetime import date
from decimal import Decimal
from pathlib import Path


def main() -> int:
    bericht = Path.cwd() / "selbsttest.txt"
    try:
        import facturx

        from zugferd.berechnung import berechne
        from zugferd.erzeugen import baue_pdf, baue_xml
        from zugferd.modell import Adresse, Firma, Kunde, Position, Rechnung
        from zugferd.plz import laender, orte_zur_plz
        from zugferd.stammdaten import pruefe_vor_erzeugung

        firma = Firma("Beispiel Handels GmbH", Adresse("Beispielweg 1", "12345", "Beispielstadt"),
                      iban="DE02120300000000202051", ust_id="DE136695976", handelsregister="HRB 12345")
        kunde = Kunde("K-1", "Swiss Client AG", Adresse("Bahnhofstrasse 1", "8001", "Zürich", "CH"),
                      steuerfall="ausland_nicht_steuerbar")
        r = Rechnung("RE-TEST", date(2026, 3, 5), date(2026, 3, 5),
                     [Position("Beratung", Decimal("2"), "HUR", Decimal("100"), Decimal("0"))])
        assert pruefe_vor_erzeugung(r, kunde, firma) == [], "stdnum (IBAN/USt-ID) fehlt"
        assert orte_zur_plz("10115") == [("Berlin", "DE")], "plz.csv fehlt"
        assert laender()[0] == ("Deutschland", "DE"), "laender.json fehlt"
        s = berechne(r, kunde)
        pdf = facturx.generate_from_binary(baue_pdf(r, kunde, firma, s), baue_xml(r, kunde, firma, s),
                                           flavor="factur-x", level="en16931", check_xsd=True)
        assert facturx.get_xml_from_pdf(pdf, check_xsd=True)[0] == "factur-x.xml"
        bericht.write_text(f"OK – ZUGFeRD-PDF mit {len(pdf)} Bytes erzeugt\n", encoding="utf-8")
        return 0
    except Exception:
        bericht.write_text(traceback.format_exc(), encoding="utf-8")
        return 1


if __name__ == "__main__":
    sys.exit(main())
