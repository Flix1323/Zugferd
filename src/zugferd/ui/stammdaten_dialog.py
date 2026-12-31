"""Formular-Dialog zum Anlegen/Bearbeiten von Kunden und Firmen."""
import asyncio
from collections.abc import Callable

import flet as ft

from zugferd.modell import Adresse, Firma, Kunde, RechnungsFehler
from zugferd.plz import laender, landname, orte_zur_plz, strassen_vorschlaege
from zugferd.stammdaten import pruefe_firma, pruefe_kunde

STEUERFALL_TEXT = {"inland": "Inland", "ausland_nicht_steuerbar": "Ausland, nicht steuerbar"}


async def oeffne_dialog(page: ft.Page, art: str, eintrag: Firma | Kunde | None = None,
                        vorlage: Firma | Kunde | None = None,
                        beim_speichern: Callable[[Firma | Kunde], None] = lambda neu: None) -> Firma | Kunde | None:
    """Formular für art = "kunde" | "firma". Gibt den gespeicherten Eintrag zurück, bei Abbruch None.

    eintrag:        vorhandener Eintrag zum Bearbeiten (None = neu anlegen)
    vorlage:        Vorbelegung für einen neuen Eintrag (aus der Excel)
    beim_speichern: wird mit dem geprüften Eintrag aufgerufen und speichert ihn; ein RechnungsFehler
                    daraus (z. B. doppelte Kundennummer) erscheint im Dialog, der dann offen bleibt.
    """
    kunde_art = art == "kunde"
    start = eintrag or vorlage   # woraus die Felder vorbelegt werden (kann None sein)
    ergebnis: asyncio.Future = asyncio.get_running_loop().create_future()

    def feld(label: str, attribut: str, **optionen) -> ft.TextField:
        """Textfeld, vorbelegt mit start.<attribut> (None → leer)."""
        wert = getattr(start, attribut, "") if start else ""
        return ft.TextField(label=label, value="" if wert is None else str(wert), **optionen)

    # ---------- Felder ----------
    adresse = start.adresse if start else Adresse("", "", "")
    name = feld("Name *", "name", autofocus=True)
    strasse = ft.TextField(label="Straße *", value=adresse.strasse)
    plz = ft.TextField(label="PLZ *", value=adresse.plz, width=120)
    ort = ft.TextField(label="Ort *", value=adresse.ort, expand=True)
    land = ft.Dropdown(label="Land *", value=adresse.land, enable_filter=True, editable=True, menu_height=300,
                       options=[ft.DropdownOption(key=iso, text=landname) for landname, iso in laender()])
    plz_auswahl = ft.Row(wrap=True)        # Knöpfe, wenn eine PLZ zu mehreren Orten passt
    strassen_auswahl = ft.Row(wrap=True)   # Straßenvorschläge von OpenPLZ
    ust_id = feld("USt-ID", "ust_id", helper="USt-ID oder Steuernummer ist Pflicht" if not kunde_art else "optional")
    email = feld("E-Mail", "email")
    meldungen = ft.Text(color=ft.Colors.RED)

    if kunde_art:
        kundennummer = feld("Kundennummer *", "kundennummer")
        ansprechpartner = feld("Ansprechpartner", "ansprechpartner")
        steuerfall = ft.Dropdown(label="Steuerfall *", value=start.steuerfall if start else "inland",
                                 options=[ft.DropdownOption(key=k, text=t) for k, t in STEUERFALL_TEXT.items()])
        spezielle = [kundennummer, ansprechpartner, steuerfall]
    else:
        steuernummer = feld("Steuernummer", "steuernummer", helper="USt-ID oder Steuernummer ist Pflicht")
        handelsregister = feld("Handelsregister", "handelsregister", hint_text="z. B. HRB 12345 · Amtsgericht …")
        geschaeftsfuehrer = feld("Geschäftsführer", "geschaeftsfuehrer")
        telefon = feld("Telefon", "telefon")
        web = feld("Web", "web")
        bankname = feld("Bank", "bankname")
        iban = feld("IBAN *", "iban")
        bic = feld("BIC", "bic")
        zahlungsbedingungen = feld("Zahlungsbedingungen", "zahlungsbedingungen", multiline=True, min_lines=2)
        zahlungsziel_tage = feld("Zahlungsziel (Tage)", "zahlungsziel_tage", width=160,
                                 input_filter=ft.NumbersOnlyInputFilter())
        hinweis_nicht_steuerbar = feld("Hinweis bei nicht steuerbaren Auslandsleistungen", "hinweis_nicht_steuerbar",
                                       multiline=True)
        if start is None:
            zahlungsziel_tage.value = "14"
            hinweis_nicht_steuerbar.value = Firma.__dataclass_fields__["hinweis_nicht_steuerbar"].default
        spezielle = [steuernummer, handelsregister, geschaeftsfuehrer, telefon, web, bankname, iban, bic,
                     zahlungsbedingungen, zahlungsziel_tage, hinweis_nicht_steuerbar]

    # ---------- Felder → Objekt ----------
    def aus_feldern() -> Kunde | Firma:
        """Baut aus den Feldern einen Kunden bzw. eine Firma. Leere optionale Felder → None bzw. ""."""
        def text(f: ft.TextField) -> str:
            return (f.value or "").strip()

        def oder_none(f: ft.TextField) -> str | None:
            return text(f) or None

        adr = Adresse(text(strasse), text(plz), text(ort), land.value or "DE")
        if kunde_art:
            return Kunde(kundennummer=text(kundennummer), name=text(name), adresse=adr,
                         ansprechpartner=text(ansprechpartner), ust_id=oder_none(ust_id), email=text(email),
                         steuerfall=steuerfall.value)
        return Firma(name=text(name), adresse=adr, iban=text(iban), bankname=text(bankname), bic=text(bic),
                     ust_id=oder_none(ust_id), steuernummer=oder_none(steuernummer),
                     handelsregister=oder_none(handelsregister), geschaeftsfuehrer=oder_none(geschaeftsfuehrer),
                     telefon=text(telefon), email=text(email), web=text(web),
                     zahlungsbedingungen=text(zahlungsbedingungen),
                     zahlungsziel_tage=int(text(zahlungsziel_tage) or 14),
                     hinweis_nicht_steuerbar=text(hinweis_nicht_steuerbar))

    # ---------- PLZ → Ort ----------
    def waehle_ort(ort_name: str, iso: str) -> None:
        ort.value, land.value = ort_name, iso
        plz_auswahl.controls = []
        page.update()

    def plz_geaendert(e) -> None:
        """Eindeutige PLZ → Ort und Land setzen; mehrdeutig → Auswahlknöpfe in plz_auswahl; unbekannt → nichts."""
        orte = orte_zur_plz(plz.value or "")
        plz_auswahl.controls = []
        if len(orte) == 1:
            waehle_ort(*orte[0])            # * packt das Tupel (ort, land) in zwei Argumente aus
            return
        plz_auswahl.controls = [
            ft.TextButton(f"{plz.value.strip()} {ort_name} ({landname(iso)})",
                          on_click=lambda e, o=ort_name, i=iso: waehle_ort(o, i))   # o=…, i=…: Wert jetzt festhalten
            for ort_name, iso in orte
        ]
        page.update()

    # ---------- Straßenvorschläge (online, verzögert) ----------
    laufende_suche: dict[str, asyncio.Task] = {}

    async def suche_strassen() -> None:
        await asyncio.sleep(0.4)   # erst suchen, wenn 400 ms nicht mehr getippt wurde
        # strassen_vorschlaege wartet aufs Netz → in einem eigenen Thread, damit das Fenster nicht einfriert
        vorschlaege = await asyncio.to_thread(strassen_vorschlaege, plz.value, strasse.value, land.value)
        strassen_auswahl.controls = [
            ft.TextButton(v, on_click=lambda e, v=v: waehle_strasse(v)) for v in vorschlaege if v != strasse.value
        ][:6]
        page.update()

    def waehle_strasse(vorschlag: str) -> None:
        strasse.value = vorschlag
        strassen_auswahl.controls = []
        page.update()

    async def strasse_geaendert(e) -> None:
        if alte := laufende_suche.pop("aktiv", None):
            alte.cancel()          # vorige Suche abbrechen – es zählt nur die letzte Eingabe
        laufende_suche["aktiv"] = asyncio.create_task(suche_strassen())   # im dict gemerkt, sonst räumt Python sie weg

    # ---------- Speichern / Abbrechen ----------
    def speichern(e) -> None:
        """aus_feldern → pruefe_* → beim_speichern → Dialog schließen; Meldungen rot anzeigen."""
        neu = aus_feldern()
        fehler = pruefe_kunde(neu) if kunde_art else pruefe_firma(neu)
        if not fehler:
            try:
                beim_speichern(neu)
            except RechnungsFehler as f:
                fehler = [str(f)]
        if fehler:
            meldungen.value = "\n".join(fehler)
            page.update()
            return
        ergebnis.set_result(neu)

    def abbrechen(e) -> None:
        ergebnis.set_result(None)

    plz.on_change = plz_geaendert
    strasse.on_change = strasse_geaendert

    titel = ("Kunde" if kunde_art else "Eigene Firma") + (" bearbeiten" if eintrag else " anlegen")
    dialog = ft.AlertDialog(
        modal=True,
        title=ft.Text(titel),
        content=ft.Container(
            width=520,
            content=ft.Column(
                [name, ft.Row([plz, ort]), plz_auswahl, land, strasse, strassen_auswahl, ust_id, email,
                 *spezielle, meldungen],
                scroll=ft.ScrollMode.AUTO, tight=True,
            ),
        ),
        actions=[ft.TextButton("Abbrechen", on_click=abbrechen),
                 ft.FilledButton("Speichern", icon=ft.Icons.SAVE, on_click=speichern)],
    )
    page.show_dialog(dialog)
    gespeichert = await ergebnis   # wartet, bis speichern/abbrechen ein Ergebnis setzt
    page.pop_dialog()
    return gespeichert
