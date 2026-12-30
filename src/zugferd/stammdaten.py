"""firmen.json / kunden.json / einstellungen.json laden, speichern, prüfen."""
from dataclasses import asdict
from zugferd.modell import Kunde, Firma, Adresse, Rechnung
import json
import os
from pathlib import Path
from stdnum import iban
from stdnum.eu import vat

STEUERFAELLE = {"inland", "ausland_nicht_steuerbar"}


def datenordner() -> Path:
    if os.name == "nt":
        ordner = Path(os.environ["APPDATA"]) / "ZUGFeRD"
    else:
        ordner = Path.home() / ".zugferd"
    ordner.mkdir(parents=True, exist_ok=True)
    return ordner


def _schreibe_json(pfad: Path, daten: list | dict) -> None:
    with open(pfad, "w", encoding="utf-8") as datei:
        json.dump(daten, datei, ensure_ascii=False, indent=2)


def _lese_json(pfad: Path, leer: list | dict) -> list | dict:
    if not pfad.exists():
        return leer
    with open(pfad, encoding="utf-8") as datei:
        daten = json.load(datei)
    return daten


def _pruefe_pflichtfelder(name: str, adresse: Adresse) -> list[str]:
    meldungen = []
    for wert, feld in ((name, "Name"), (adresse.strasse, "Straße"), (adresse.plz, "PLZ"), (adresse.ort, "Ort")):
        if not wert.strip():
            meldungen.append(f"{feld} fehlt")
    return meldungen


def _pruefe_ust_id(ust_id: str | None) -> list[str]:
    if ust_id and not vat.is_valid(ust_id):
        return [f"USt-ID „{ust_id}“ ist ungültig."]
    return []


def pruefe_firma(firma: Firma, hat_auslandskunden: bool = False) -> list[str]:
    meldungen = _pruefe_pflichtfelder(firma.name, firma.adresse)
    meldungen += _pruefe_ust_id(firma.ust_id)
    if not iban.is_valid(firma.iban):
        meldungen.append("IBAN ist ungültig.")
    if not firma.ust_id and not firma.steuernummer:
        meldungen.append("USt-ID oder Steuernummer fehlt.")
    if hat_auslandskunden and not firma.handelsregister:
        meldungen.append("Handelsregister fehlt (Pflicht bei Rechnungen ins Ausland).")
    return meldungen


def pruefe_kunde(kunde: Kunde) -> list[str]:
    meldungen = _pruefe_pflichtfelder(kunde.name, kunde.adresse)
    if kunde.steuerfall == "inland":  # Auslands-USt-ID (z. B. Schweizer UID) kommt nicht in die XML (BR-O-02)
        meldungen += _pruefe_ust_id(kunde.ust_id)
    if kunde.steuerfall not in STEUERFAELLE:
        meldungen.append(f"Steuerfall „{kunde.steuerfall}“ ist ungültig.")
    return meldungen


def pruefe_vor_erzeugung(rechnung: Rechnung, kunde: Kunde, firma: Firma) -> list[str]:
    """Alles, was vor dem Erzeugen stimmen muss – Stammdaten können seit dem Speichern veraltet sein."""
    ausland = kunde.steuerfall == "ausland_nicht_steuerbar"
    meldungen = pruefe_firma(firma, hat_auslandskunden=ausland)
    meldungen += pruefe_kunde(kunde)
    if not ausland and rechnung.kunden_ust_id and not vat.is_valid(rechnung.kunden_ust_id):
        meldungen.append(f"USt-ID „{rechnung.kunden_ust_id}“ aus der Excel ist ungültig.")
    return meldungen


def speichere_kunden(ordner: Path, kunden: list[Kunde]) -> None:
    _schreibe_json(ordner / "kunden.json", [asdict(k) for k in kunden])


def speichere_firmen(ordner: Path, firmen: list[Firma]) -> None:
    _schreibe_json(ordner / "firmen.json", [asdict(k) for k in firmen])


def speichere_einstellungen(ordner: Path, werte: dict) -> None:
    _schreibe_json(ordner / "einstellungen.json", werte)


def lade_kunden(ordner: Path) -> list[Kunde]:
    daten = _lese_json(ordner / "kunden.json", [])
    return [Kunde(**{**k, "adresse": Adresse(**k["adresse"])}) for k in daten]


def lade_firmen(ordner: Path) -> list[Firma]:
    daten = _lese_json(ordner / "firmen.json", [])
    return [Firma(**{**k, "adresse": Adresse(**k["adresse"])}) for k in daten]


def lade_einstellungen(ordner: Path) -> dict:
    return _lese_json(ordner / "einstellungen.json", {})


def finde_kunde(kunden: list[Kunde], name: str) -> Kunde | None:
    gesucht = name.strip().casefold()
    return next((k for k in kunden if k.name.strip().casefold() == gesucht), None)
