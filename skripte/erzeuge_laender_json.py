"""Erzeugt src/zugferd/daten/laender.json ({ISO-Code: deutscher Name}) aus pycountry.

pycountry ist keine Abhängigkeit des Programms, nur dieses Skripts:
    uv run --with pycountry python skripte/erzeuge_laender_json.py
"""
import gettext
import json
from pathlib import Path

import pycountry

ZIEL = Path(__file__).parent.parent / "src" / "zugferd" / "daten" / "laender.json"

deutsch = gettext.translation("iso3166-1", pycountry.LOCALES_DIR, languages=["de"])
laender = {land.alpha_2: deutsch.gettext(land.name) for land in pycountry.countries}
ZIEL.write_text(json.dumps(dict(sorted(laender.items())), ensure_ascii=False, indent=1), encoding="utf-8")
print(f"{ZIEL}: {len(laender)} Länder")
