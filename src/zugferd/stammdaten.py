"""firmen.json / kunden.json / einstellungen.json laden, speichern, prüfen."""
import json
import os
import re
from dataclasses import asdict
from pathlib import Path

from stdnum import iban
from stdnum.eu import vat

from zugferd.modell import Adresse, Firma, Kunde, Rechnung, RechnungsFehler
from zugferd.plz import laender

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
    if not kunde.kundennummer.strip():
        meldungen.insert(0, "Kundennummer fehlt.")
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


def adress_abweichungen(adressblock: list[str], kunde: Kunde) -> list[str]:
    """Stehen Name, Straße und „PLZ Ort“ der Stammdaten im Excel-Adressblock?

    Vergleich ohne Groß-/Kleinschreibung und überzählige Leerzeichen, Reihenfolge egal.
    Leerer Adressblock → nichts zu vergleichen → [].
    """

    def norm(text: str) -> str:
        return " ".join(text.split()).casefold()

    if not adressblock:
        return []
    vorhanden = {norm(zeile) for zeile in adressblock}
    pruefungen = [("Name", kunde.name), ("Straße", kunde.adresse.strasse),
                  ("PLZ/Ort", f"{kunde.adresse.plz} {kunde.adresse.ort}")]
    return [f"{feld} weicht ab: „{wert}“ aus den Stammdaten steht nicht im Excel-Adressblock."
            for feld, wert in pruefungen if norm(wert) not in vorhanden]


def aus_adressblock(adressblock: list[str]) -> Kunde:
    """Neuen Kunden aus dem Excel-Adressblock vorbelegen (Kundennummer bleibt leer).

    Die Zeile mit der PLZ wird gesucht: davor die Straße, erste Zeile der Name, dazwischen der Ansprechpartner,
    danach das Land (deutscher Name → ISO-Code, sonst DE). Ohne PLZ-Zeile wird nur der Name übernommen.
    """
    zeilen = [zeile.strip() for zeile in adressblock if zeile.strip()]
    name = zeilen[0] if zeilen else ""
    for i, zeile in enumerate(zeilen):
        if i >= 2 and (treffer := re.match(r"(\d{4,5})\s+(.+)", zeile)):
            strasse = zeilen[i - 1]
            ansprechpartner = " ".join(zeilen[1:i - 1])
            plz, ort = treffer[1], treffer[2]
            land = "DE"
            if i + 1 < len(zeilen):
                gesucht = zeilen[i + 1].casefold()
                land = next((iso for landname, iso in laender() if landname.casefold() == gesucht), "DE")
            return Kunde("", name, Adresse(strasse, plz, ort, land), ansprechpartner=ansprechpartner)
    return Kunde("", name, Adresse("", "", ""))


def uebernehme(eintraege: list, neu: Kunde | Firma, alt: Kunde | Firma | None = None) -> list:
    """Neue Liste: alt durch neu ersetzt (gleiche Stelle) bzw. neu angehängt.

    Kundennummer (Kunde) bzw. Name (Firma) muss eindeutig sein, sonst RechnungsFehler.
    """

    def schluessel(e) -> str:
        return e.kundennummer if isinstance(e, Kunde) else e.name

    if any(schluessel(e) == schluessel(neu) for e in eintraege if e is not alt):
        raise RechnungsFehler(f"„{schluessel(neu)}“ ist schon vergeben.")
    if alt is not None:
        return [neu if e is alt else e for e in eintraege]
    return [*eintraege, neu]


def naechste_kundennummer(kunden: list[Kunde]) -> str:
    """Vorschlag: höchste vorhandene Nummer + 1 im selben Format („K-1001“ → „K-1002“), sonst „K-0001“."""
    beste = None
    for k in kunden:
        if treffer := re.fullmatch(r"(.*?)(\d+)", k.kundennummer.strip()):
            if beste is None or int(treffer[2]) > int(beste[2]):
                beste = treffer
    if beste is None:
        return "K-0001"
    praefix, zahl = beste[1], beste[2]
    return f"{praefix}{int(zahl) + 1:0{len(zahl)}d}"
