"""Hauptfenster: Excel wählen, Kunde/Firma wählen, erzeugen, speichern, archivieren, drucken."""
import asyncio
import dataclasses
import tempfile
from pathlib import Path

import flet as ft

from zugferd.ablage import archiviere, dateiname, drucke, oeffne, speichere
from zugferd.erzeugen import _euro, erzeuge
from zugferd.excel_import import lese_absender, lese_rechnung
from zugferd.modell import Firma, Kunde, RechnungsFehler
from zugferd.stammdaten import (adress_abweichungen, aus_adressblock, datenordner, finde_kunde, lade_einstellungen,
                                lade_firmen, lade_kunden, naechste_kundennummer, speichere_einstellungen,
                                speichere_firmen, speichere_kunden, uebernehme)
from zugferd.ui.stammdaten_dialog import oeffne_dialog

# Farbrollen – je Rolle ein Wert für hell und einer für dunkel, Flet wechselt beim Umschalten automatisch
HELL = ft.ColorScheme(
    primary="#1F3A5F", on_primary="#FFFFFF",              # Tinte: Schrift, Schrittnummern, Hauptknopf
    surface_container_low="#F4F6F8",                      # Papier: Fensterhintergrund
    surface_container_lowest="#FFFFFF",                   # Beleg: Ergebniskarte, Felder
    outline_variant="#D5DBE3",                            # Linie: Rahmen
    tertiary="#2E7D4F",                                   # Stempel: „geprüft“, Erfolg
    error="#B3261E",                                      # Fehlerleiste
)
DUNKEL = ft.ColorScheme(
    primary="#A9C7EC", on_primary="#0E2238",
    surface_container_low="#15191E",
    surface_container_lowest="#1F252C",                   # Karte heller als der Hintergrund
    outline_variant="#38424D",
    tertiary="#7FCFA3",
    error="#FFB4AB",
)
WARNUNG = {ft.ThemeMode.LIGHT: "#9A6700", ft.ThemeMode.DARK: "#E8B44A"}   # Adresshinweis (keine Material-Rolle)
TINTE, PAPIER, BELEG, LINIE = (ft.Colors.PRIMARY, ft.Colors.SURFACE_CONTAINER_LOW,
                               ft.Colors.SURFACE_CONTAINER_LOWEST, ft.Colors.OUTLINE_VARIANT)
STEMPEL, FEHLER, LEISE = ft.Colors.TERTIARY, ft.Colors.ERROR, ft.Colors.ON_SURFACE_VARIANT


def schritt(nummer: int, titel: str, *inhalt: ft.Control) -> ft.Row:
    """Ein Arbeitsschritt: Nummer im Kreis, daneben Überschrift und Bedienelemente."""
    kreis = ft.Container(ft.Text(str(nummer), color=ft.Colors.ON_PRIMARY, weight=ft.FontWeight.W_600),
                         width=28, height=28, border_radius=14, bgcolor=TINTE, alignment=ft.Alignment.CENTER)
    return ft.Row([kreis, ft.Column([ft.Text(titel, size=15, weight=ft.FontWeight.W_600, color=TINTE), *inhalt],
                                    spacing=10, expand=True)],
                  vertical_alignment=ft.CrossAxisAlignment.START, spacing=14)


async def main(page: ft.Page):
    page.title = "ZUGFeRD-Rechnung"
    page.window.width, page.window.height = 680, 760
    page.window.min_width, page.window.min_height = 560, 640
    page.theme = ft.Theme(color_scheme_seed="#1F3A5F", color_scheme=HELL)
    page.dark_theme = ft.Theme(color_scheme_seed="#1F3A5F", color_scheme=DUNKEL)
    page.bgcolor = PAPIER
    page.padding = 28
    page.scroll = ft.ScrollMode.AUTO

    # ---------- Daten ----------
    ordner = datenordner()
    kunden = lade_kunden(ordner)
    firmen = lade_firmen(ordner)
    einstellungen = lade_einstellungen(ordner)
    ergebnis = {}  # nach dem Erzeugen: {"rechnung": …, "summen": …, "pdf": …}
    excel = {}  # nach dem Einlesen: {"pfad": Path, "adressblock": [...], "kunden_ust_id": str | None}

    picker = ft.FilePicker()
    page.services.append(picker)

    def kunden_optionen() -> list[ft.DropdownOption]:
        """Liest kunden erst beim Aufruf – nach dem Speichern also die neue Liste."""
        return [ft.DropdownOption(key=k.kundennummer, text=f"{k.name} ({k.kundennummer})") for k in kunden]

    def firmen_optionen() -> list[ft.DropdownOption]:
        return [ft.DropdownOption(key=f.name, text=f.name) for f in firmen]

    # ---------- Bedienelemente ----------
    excel_feld = ft.TextField(label="Excel-Datei", read_only=True, expand=True, bgcolor=BELEG)
    kunde_auswahl = ft.Dropdown(label="Kunde", options=kunden_optionen(), expand=True, bgcolor=BELEG)
    firma_auswahl = ft.Dropdown(
        label="Eigene Firma",
        options=firmen_optionen(),
        value=einstellungen.get("gemerkte_firma") or (firmen[0].name if len(firmen) == 1 else None),
        expand=True,
        bgcolor=BELEG,
    )
    merken = ft.Checkbox(label="als Standard merken", value="gemerkte_firma" in einstellungen)
    hinweis = ft.Text(size=13)
    status_symbol = ft.Icon(ft.Icons.CHECK_CIRCLE_OUTLINE, size=20)
    status = ft.Text(expand=True)
    status_leiste = ft.Container(ft.Row([status_symbol, status], spacing=10), visible=False,
                                 padding=ft.Padding.symmetric(horizontal=14, vertical=10), border_radius=8)
    erzeugen_knopf = ft.FilledButton("Rechnung erzeugen", icon=ft.Icons.RECEIPT_LONG, disabled=True, height=44)
    vorschau_knopf = ft.OutlinedButton("Ansehen", icon=ft.Icons.VISIBILITY, disabled=True)
    speichern_knopf = ft.OutlinedButton("Speichern unter", icon=ft.Icons.SAVE, disabled=True)
    archiv_knopf = ft.OutlinedButton("Archivieren", icon=ft.Icons.ARCHIVE, disabled=True)
    druck_knopf = ft.OutlinedButton("Drucken", icon=ft.Icons.PRINT, disabled=True)
    aktionen = (vorschau_knopf, speichern_knopf, archiv_knopf, druck_knopf)  # gelten nur für die erzeugte PDF
    mail_knopf = ft.TextButton("Per Mail", icon=ft.Icons.MAIL, disabled=True, tooltip="kommt später")

    # Beleg: zeigt nach dem Erzeugen, was entstanden ist
    beleg_nummer = ft.Text(size=16, weight=ft.FontWeight.W_600, color=TINTE)
    beleg_kunde = ft.Text(size=13, color=LEISE)
    beleg_betrag = ft.Text(size=36, weight=ft.FontWeight.W_700, color=TINTE)
    stempel = ft.Container(
        ft.Row([ft.Icon(ft.Icons.VERIFIED, color=STEMPEL, size=18),
                ft.Column([ft.Text("geprüft", color=STEMPEL, weight=ft.FontWeight.W_600, size=13),
                           ft.Text("EN 16931", color=STEMPEL, size=11)], spacing=0)], spacing=6),
        border=ft.Border.all(1.5, STEMPEL), border_radius=6, padding=ft.Padding.symmetric(horizontal=8, vertical=4),
        rotate=ft.Rotate(-0.04),   # leicht schief wie ein echter Stempel
    )
    beleg_inhalt = ft.Column([
        ft.Row([ft.Column([beleg_nummer, beleg_kunde], spacing=2, expand=True), stempel],
               vertical_alignment=ft.CrossAxisAlignment.START),
        ft.Container(beleg_betrag, alignment=ft.Alignment.CENTER_RIGHT, padding=ft.Padding.only(top=18, bottom=8)),
    ], visible=False)
    beleg_leer = ft.Text("Noch keine Rechnung erzeugt. Excel wählen, Kunde und Firma prüfen, dann erzeugen.",
                         color=LEISE, size=13)
    beleg = ft.Container(
        ft.Column([beleg_leer, beleg_inhalt, ft.Divider(color=LINIE),
                   ft.Row([*aktionen, mail_knopf], wrap=True, spacing=8)], spacing=8),
        bgcolor=BELEG, border=ft.Border.all(1, LINIE), border_radius=12, padding=20,
    )

    def modus_anwenden() -> None:
        """Hell/dunkel setzen; das Symbol zeigt, wohin ein Klick umschaltet (Mond → dunkel, Sonne → hell)."""
        dunkel = page.theme_mode == ft.ThemeMode.DARK
        modus_knopf.icon = ft.Icons.LIGHT_MODE_OUTLINED if dunkel else ft.Icons.DARK_MODE_OUTLINED
        modus_knopf.tooltip = "Helles Design" if dunkel else "Dunkles Design"
        hinweis.color = WARNUNG[page.theme_mode]

    def modus_umschalten(e) -> None:
        page.theme_mode = ft.ThemeMode.LIGHT if page.theme_mode == ft.ThemeMode.DARK else ft.ThemeMode.DARK
        einstellungen["dunkel"] = page.theme_mode == ft.ThemeMode.DARK
        speichere_einstellungen(ordner, einstellungen)
        modus_anwenden()
        page.update()

    modus_knopf = ft.IconButton(on_click=modus_umschalten)
    page.theme_mode = ft.ThemeMode.DARK if einstellungen.get("dunkel") else ft.ThemeMode.LIGHT
    modus_anwenden()

    # ---------- Hilfen ----------
    def zeige(text: str, farbe=None) -> None:
        """Meldungsleiste: ft.Colors.RED = Fehler, sonst Erfolg. Leerer Text blendet sie aus."""
        fehler = farbe == ft.Colors.RED
        status.value = text
        status.color = FEHLER if fehler else STEMPEL
        status_symbol.icon = ft.Icons.ERROR_OUTLINE if fehler else ft.Icons.CHECK_CIRCLE_OUTLINE
        status_symbol.color = status.color
        status_leiste.bgcolor = ft.Colors.with_opacity(0.08, status.color)
        status_leiste.visible = bool(text)
        page.update()

    def pruefe_knoepfe() -> None:
        """„PDF erzeugen“ nur, wenn Excel, Kunde und Firma gewählt sind."""
        erzeugen_knopf.disabled = not all([excel_feld.value, kunde_auswahl.value, firma_auswahl.value])

    def verwerfe_ergebnis() -> None:
        ergebnis.clear()
        status.value, status_leiste.visible = "", False
        beleg_inhalt.visible, beleg_leer.visible = False, True
        for knopf in aktionen:
            knopf.disabled = True

    def zeige_adresshinweis() -> None:
        """Gelber Hinweis, wenn die Anschrift der Stammdaten nicht zur Excel passt."""
        kunde = next((k for k in kunden if k.kundennummer == kunde_auswahl.value), None)
        if kunde is None:
            return
        hinweis.value = "\n".join(adress_abweichungen(excel.get("adressblock", []), kunde))

    # ---------- Ereignisse ----------
    async def excel_waehlen(e) -> None:
        """Datei wählen → Feld füllen → Kunden aus dem Adressblock vorschlagen."""
        dateien = await picker.pick_files(allowed_extensions=["xlsx"])
        if not dateien:
            return
        verwerfe_ergebnis()
        excel.clear()
        hinweis.value = ""
        excel_feld.value = dateien[0].path
        try:
            r = lese_rechnung(Path(dateien[0].path))
        except RechnungsFehler as fehler:
            zeige(str(fehler), ft.Colors.RED)
            pruefe_knoepfe()
            page.update()
            return
        excel.update(pfad=Path(dateien[0].path), adressblock=r.adressblock, kunden_ust_id=r.kunden_ust_id)
        treffer = finde_kunde(kunden, r.adressblock[0]) if r.adressblock else None
        if treffer:
            kunde_auswahl.value = treffer.kundennummer
            zeige_adresshinweis()
        pruefe_knoepfe()
        page.update()
        # Erster Start bzw. neuer Kunde: Formulare gleich vorausgefüllt aus der Excel öffnen
        if not firmen:
            await firma_dialog(neu=True)
        if not treffer:
            await kunde_dialog(neu=True)
            if not kunde_auswahl.value:
                hinweis.value = ("Kunde nicht in den Stammdaten. Mit dem Personen-Symbol neben „Kunde“ anlegen – "
                                 "die Anschrift aus der Excel wird übernommen.")
                page.update()

    def auswahl_geaendert(e) -> None:
        """Kunde oder Firma geändert → Knöpfe prüfen, gemerkte Firma speichern."""
        pruefe_knoepfe()
        if merken.value and firma_auswahl.value:
            einstellungen["gemerkte_firma"] = firma_auswahl.value
        else:
            einstellungen.pop("gemerkte_firma", None)
        speichere_einstellungen(ordner, einstellungen)
        verwerfe_ergebnis()
        zeige_adresshinweis()
        page.update()

    def erzeugen(e) -> None:
        """erzeuge(...) aufrufen, Ergebnis merken, Status zeigen, Aktionsknöpfe freischalten."""
        kunde = next(k for k in kunden if k.kundennummer == kunde_auswahl.value)
        firma = next(f for f in firmen if f.name == firma_auswahl.value)
        try:
            ergebnis["rechnung"], ergebnis["summen"], ergebnis["pdf"] = erzeuge(Path(excel_feld.value), kunde, firma)
        except RechnungsFehler as fehler:
            zeige(str(fehler), ft.Colors.RED)
            return
        ergebnis["kunde"] = kunde
        beleg_nummer.value = ergebnis["rechnung"].nummer
        beleg_kunde.value = kunde.name
        beleg_betrag.value = f"{_euro(ergebnis['summen'].brutto)} EUR"
        beleg_inhalt.visible, beleg_leer.visible = True, False
        zeige("")
        for knopf in aktionen:
            knopf.disabled = False
        vorschau(e)
        page.update()

    excel_knopf = ft.IconButton(ft.Icons.FOLDER_OPEN, tooltip="Excel wählen", on_click=excel_waehlen)
    kunde_auswahl.on_select = auswahl_geaendert
    firma_auswahl.on_select = auswahl_geaendert
    merken.on_change = auswahl_geaendert
    erzeugen_knopf.on_click = erzeugen

    # ---------- Stammdaten-Dialog ----------
    async def kunde_dialog(neu: bool, alt: Kunde | None = None, auswaehlen: bool = True) -> None:
        """Kunden anlegen (vorbelegt aus der Excel) oder bearbeiten – ohne alt den gewählten.

        auswaehlen=False (aus der Übersicht): die Auswahl im Hauptfenster nur nachziehen, wenn genau dieser
        Kunde gewählt war, z. B. weil sich seine Kundennummer geändert hat.
        """
        if not neu and alt is None:
            alt = next((k for k in kunden if k.kundennummer == kunde_auswahl.value), None)
        vorlage = None
        if neu and excel.get("adressblock"):
            vorlage = dataclasses.replace(aus_adressblock(excel["adressblock"]),
                                          kundennummer=naechste_kundennummer(kunden),
                                          ust_id=excel.get("kunden_ust_id"))

        def speichern(k) -> None:
            nonlocal kunden                       # das kunden aus main neu zuweisen, nicht ein lokales anlegen
            liste = uebernehme(kunden, k, alt)    # doppelte Nummer → RechnungsFehler → Dialog bleibt offen
            speichere_kunden(ordner, liste)
            kunden = liste                        # erst nach erfolgreichem Speichern übernehmen

        gespeichert = await oeffne_dialog(page, "kunde", alt, vorlage=vorlage, beim_speichern=speichern)
        if gespeichert:
            war_gewaehlt = alt is not None and kunde_auswahl.value == alt.kundennummer
            kunde_auswahl.options = kunden_optionen()
            if auswaehlen or war_gewaehlt:
                kunde_auswahl.value = gespeichert.kundennummer
            auswahl_geaendert(None)               # Knöpfe, Adresshinweis, altes Ergebnis verwerfen

    async def kunde_neu(e) -> None:
        await kunde_dialog(neu=True)

    async def kunde_aendern(e) -> None:
        await kunde_dialog(neu=False)

    async def firma_dialog(neu: bool, alt: Firma | None = None, auswaehlen: bool = True) -> None:
        """Firma anlegen (vorbelegt aus der gewählten Excel) oder bearbeiten – ohne alt die gewählte."""
        if not neu and alt is None:
            alt = next((f for f in firmen if f.name == firma_auswahl.value), None)
        vorlage = None
        if neu and excel.get("pfad"):
            try:
                vorlage = lese_absender(excel["pfad"])
            except RechnungsFehler:
                pass                                  # dann eben ein leeres Formular

        def speichern(f) -> None:
            nonlocal firmen                       # das firmen aus main neu zuweisen, nicht ein lokales anlegen
            liste = uebernehme(firmen, f, alt)    # doppelter Name → RechnungsFehler → Dialog bleibt offen
            speichere_firmen(ordner, liste)
            firmen = liste                        # erst nach erfolgreichem Speichern übernehmen

        gespeichert = await oeffne_dialog(page, "firma", alt, vorlage=vorlage, beim_speichern=speichern)
        if gespeichert:
            war_gewaehlt = alt is not None and firma_auswahl.value == alt.name
            firma_auswahl.options = firmen_optionen()
            if auswaehlen or war_gewaehlt or len(firmen) == 1:
                firma_auswahl.value = gespeichert.name
            auswahl_geaendert(None)               # Knöpfe, gemerkte Firma, altes Ergebnis verwerfen

    async def firma_neu(e) -> None:
        await firma_dialog(neu=True)

    async def firma_aendern(e) -> None:
        await firma_dialog(neu=False)

    # ---------- Übersicht: alle Kunden und Firmen verwalten ----------
    def loesche_kunde(k: Kunde) -> None:
        nonlocal kunden
        liste = [x for x in kunden if x is not k]
        speichere_kunden(ordner, liste)
        kunden = liste
        kunde_auswahl.options = kunden_optionen()
        if kunde_auswahl.value == k.kundennummer:
            kunde_auswahl.value = None
        auswahl_geaendert(None)

    def loesche_firma(f: Firma) -> None:
        nonlocal firmen
        liste = [x for x in firmen if x is not f]
        speichere_firmen(ordner, liste)
        firmen = liste
        firma_auswahl.options = firmen_optionen()
        if firma_auswahl.value == f.name:
            firma_auswahl.value = None            # auswahl_geaendert vergisst dann auch die gemerkte Firma
        auswahl_geaendert(None)

    async def bestaetigt(frage: str) -> bool:
        """Kleiner Ja/Nein-Dialog über der Übersicht."""
        antwort: asyncio.Future = asyncio.get_running_loop().create_future()
        page.show_dialog(ft.AlertDialog(
            modal=True, title=ft.Text(frage),
            content=ft.Text("Bereits erzeugte und archivierte Rechnungen bleiben unverändert."),
            actions=[ft.TextButton("Abbrechen", on_click=lambda e: antwort.set_result(False)),
                     ft.FilledButton("Löschen", icon=ft.Icons.DELETE_OUTLINE, bgcolor=FEHLER,
                                     on_click=lambda e: antwort.set_result(True))]))
        ergebnis_ja = await antwort
        page.pop_dialog()
        return ergebnis_ja

    async def uebersicht(e) -> None:
        """Liste aller Kunden und eigenen Firmen: anlegen, bearbeiten, löschen."""
        liste = ft.Column(scroll=ft.ScrollMode.AUTO, spacing=0, expand=True)
        geschlossen: asyncio.Future = asyncio.get_running_loop().create_future()

        async def ausfuehren(aktion) -> None:   # nach jeder Änderung die Liste neu zeichnen
            await aktion()
            neu_zeichnen()

        async def kunde_loeschen(k: Kunde) -> None:
            if await bestaetigt(f"Kunden „{k.name}“ löschen?"):
                loesche_kunde(k)

        async def firma_loeschen(f: Firma) -> None:
            if await bestaetigt(f"Firma „{f.name}“ löschen?"):
                loesche_firma(f)

        def eintrag(symbol, titel: str, untertitel: str, bearbeiten, loeschen) -> ft.ListTile:
            return ft.ListTile(
                leading=ft.Icon(symbol, color=TINTE), title=ft.Text(titel), subtitle=ft.Text(untertitel, color=LEISE),
                trailing=ft.Row([ft.IconButton(ft.Icons.EDIT_OUTLINED, tooltip="Bearbeiten",
                                               on_click=lambda e: page.run_task(ausfuehren, bearbeiten)),
                                 ft.IconButton(ft.Icons.DELETE_OUTLINE, tooltip="Löschen", icon_color=FEHLER,
                                               on_click=lambda e: page.run_task(ausfuehren, loeschen))],
                                tight=True))

        def abschnitt(titel: str, knopf_text: str, neu) -> ft.Row:
            return ft.Row([ft.Text(titel, size=15, weight=ft.FontWeight.W_600, color=TINTE, expand=True),
                           ft.TextButton(knopf_text, icon=ft.Icons.ADD,
                                         on_click=lambda e: page.run_task(ausfuehren, neu))])

        def neu_zeichnen() -> None:
            # k=k / f=f: den Wert pro Durchlauf festhalten (sonst bearbeiten alle Knöpfe den letzten Eintrag)
            kunden_zeilen = [eintrag(ft.Icons.PERSON_OUTLINE, k.name,
                                     f"{k.kundennummer} – {k.adresse.plz} {k.adresse.ort}",
                                     lambda k=k: kunde_dialog(neu=False, alt=k, auswaehlen=False),
                                     lambda k=k: kunde_loeschen(k)) for k in kunden]
            firmen_zeilen = [eintrag(ft.Icons.STORE_OUTLINED, f.name, f"{f.adresse.plz} {f.adresse.ort}",
                                     lambda f=f: firma_dialog(neu=False, alt=f, auswaehlen=False),
                                     lambda f=f: firma_loeschen(f)) for f in firmen]
            liste.controls = [
                abschnitt(f"Kunden ({len(kunden)})", "Neuer Kunde", lambda: kunde_dialog(neu=True, auswaehlen=False)),
                *(kunden_zeilen or [ft.Text("Noch keine Kunden angelegt.", color=LEISE)]),
                ft.Divider(color=LINIE),
                abschnitt(f"Eigene Firmen ({len(firmen)})", "Neue Firma",
                          lambda: firma_dialog(neu=True, auswaehlen=False)),
                *(firmen_zeilen or [ft.Text("Noch keine Firma angelegt.", color=LEISE)]),
            ]
            page.update()

        neu_zeichnen()
        page.show_dialog(ft.AlertDialog(
            title=ft.Text("Kunden und Firmen"),
            content=ft.Container(liste, width=600, height=480),
            actions=[ft.TextButton("Schließen", on_click=lambda e: geschlossen.set_result(None))]))
        await geschlossen
        page.pop_dialog()

    # ---------- Aktionen ----------

    async def speichern(e) -> None:
        vorschlag = dateiname(ergebnis["rechnung"], ergebnis["kunde"])
        pfad = await picker.save_file(file_name=vorschlag, allowed_extensions=["pdf"])
        if not pfad:
            return
        ziel = Path(pfad).with_suffix(".pdf")
        try:
            speichere(ergebnis["pdf"], ziel)
        except RechnungsFehler as fehler:
            zeige(str(fehler), ft.Colors.RED)
            return
        zeige(f"✔ {ziel.name} gespeichert", ft.Colors.GREEN)

    async def archivieren(e) -> None:
        """Beim ersten Mal Archivordner wählen lassen und merken, dann archivieren."""
        archiv = einstellungen.get("archivordner")
        if not archiv:
            archiv = await picker.get_directory_path(dialog_title="Archivordner wählen")
            if not archiv:  # Dialog abgebrochen
                return
            einstellungen["archivordner"] = archiv
            speichere_einstellungen(ordner, einstellungen)
        try:
            pfad = archiviere(ergebnis["pdf"], ergebnis["rechnung"], ergebnis["kunde"], ergebnis["summen"],
                              Path(archiv))
        except RechnungsFehler as fehler:
            zeige(str(fehler), ft.Colors.RED)
            return
        zeige(f"✔ Archiviert: {pfad}", ft.Colors.GREEN)

    def temp_pdf() -> Path:
        """PDF in einen eigenen Temp-Ordner schreiben – eigener Ordner je Aufruf, damit eine noch
        geöffnete Vorschau (unter Windows gesperrt) das nächste Schreiben nicht blockiert."""
        pfad = Path(tempfile.mkdtemp(prefix="zugferd-")) / dateiname(ergebnis["rechnung"], ergebnis["kunde"])
        speichere(ergebnis["pdf"], pfad)
        return pfad

    def vorschau(e) -> None:
        """PDF im Standard-PDF-Programm öffnen."""
        try:
            oeffne(temp_pdf())
        except RechnungsFehler as fehler:
            zeige(str(fehler), ft.Colors.RED)

    def drucken(e) -> None:
        """PDF in den Temp-Ordner schreiben und an den Drucker schicken."""
        try:
            drucke(temp_pdf())
        except RechnungsFehler as fehler:
            zeige(str(fehler), ft.Colors.RED)
            return
        zeige("✔ An den Drucker gesendet", ft.Colors.GREEN)

    vorschau_knopf.on_click = vorschau
    speichern_knopf.on_click = speichern
    archiv_knopf.on_click = archivieren
    druck_knopf.on_click = drucken

    # ---------- Layout ----------
    page.add(
        ft.Column([
            ft.Row([ft.Text("ZUGFeRD-Rechnung", size=22, weight=ft.FontWeight.W_700, color=TINTE, expand=True),
                    ft.IconButton(ft.Icons.CONTACTS_OUTLINED, tooltip="Kunden und Firmen verwalten",
                                  on_click=uebersicht),
                    modus_knopf]),
            schritt(1, "Excel-Rechnung", ft.Row([excel_feld, excel_knopf])),
            schritt(2, "Empfänger und Absender",
                    ft.Row([kunde_auswahl,
                            ft.IconButton(ft.Icons.PERSON_ADD_ALT, tooltip="Neuer Kunde", on_click=kunde_neu),
                            ft.IconButton(ft.Icons.EDIT_OUTLINED, tooltip="Kunde bearbeiten", on_click=kunde_aendern)]),
                    hinweis,
                    ft.Row([firma_auswahl,
                            ft.IconButton(ft.Icons.ADD_BUSINESS_OUTLINED, tooltip="Neue Firma", on_click=firma_neu),
                            ft.IconButton(ft.Icons.EDIT_OUTLINED, tooltip="Firma bearbeiten",
                                          on_click=firma_aendern)]),
                    merken),
            schritt(3, "Erzeugen", ft.Row([erzeugen_knopf])),
            status_leiste,
            beleg,
        ], spacing=22)
    )
