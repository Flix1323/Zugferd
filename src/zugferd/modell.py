"""Dataclasses: Rechnung, Position, Partei, Adresse, Summen (Beträge als Decimal)."""
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal


class RechnungsFehler(Exception):
    """Fehler, den die Nutzerin sehen soll (Meldung auf Deutsch)."""


@dataclass
class Adresse:
    strasse: str
    plz: str
    ort: str
    land: str = "DE"  # ISO-Code


@dataclass
class Firma:
    name: str
    adresse: Adresse
    iban: str
    bankname: str = ""
    bic: str = ""
    ust_id: str | None = None
    steuernummer: str | None = None
    handelsregister: str | None = None
    geschaeftsfuehrer: str | None = None
    telefon: str = ""
    email: str = ""
    web: str = ""
    zahlungsbedingungen: str = ""
    zahlungsziel_tage: int = 14
    hinweis_nicht_steuerbar: str = "Nicht im Inland steuerbare Leistung."


@dataclass
class Kunde:
    kundennummer: str
    name: str
    adresse: Adresse
    ansprechpartner: str = ""
    ust_id: str | None = None
    email: str = ""
    steuerfall: str = "inland"  # "inland" | "ausland_nicht_steuerbar"


@dataclass
class Position:
    bezeichnung: str
    menge: Decimal
    einheit: str  # UN/ECE-Code, z. B. "H87"
    preis: Decimal
    ust_satz: Decimal


@dataclass
class Rechnung:
    nummer: str
    rechnungsdatum: date
    leistungsdatum: date
    positionen: list[Position]
    bestellnummer: str | None = None
    projekt: str | None = None
    kunden_ust_id: str | None = None
    adressblock: list[str] = field(default_factory=list)


@dataclass
class SteuerZeile:
    kategorie: str
    satz: Decimal | None
    basis: Decimal
    steuer: Decimal


@dataclass
class Summen:
    netto: Decimal
    steuer: Decimal
    brutto: Decimal
    steuerzeilen: list[SteuerZeile]
