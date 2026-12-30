"""Hauptfenster: Excel wählen, Kunde/Firma wählen, erzeugen, speichern, archivieren, drucken."""
import tempfile
from pathlib import Path

import flet as ft

from zugferd.ablage import archiviere, dateiname, drucke, oeffne, speichere
from zugferd.erzeugen import _euro, erzeuge
from zugferd.excel_import import lese_rechnung
from zugferd.modell import RechnungsFehler
from zugferd.stammdaten import (adress_abweichungen, datenordner, finde_kunde, lade_einstellungen, lade_firmen,
                                lade_kunden, speichere_einstellungen)


async def main(page: ft.Page):
    page.title = "ZUGFeRD-Rechnung"
    page.window.width, page.window.height = 640, 420
    page.theme_mode = ft.ThemeMode.SYSTEM
    page.padding = 24

    # ---------- Daten ----------
    ordner = datenordner()
    kunden = lade_kunden(ordner)
    firmen = lade_firmen(ordner)
    einstellungen = lade_einstellungen(ordner)
    ergebnis = {}  # nach dem Erzeugen: {"rechnung": …, "summen": …, "pdf": …}
    excel = {}  # nach dem Einlesen: {"adressblock": [...]}

    picker = ft.FilePicker()
    page.services.append(picker)

    # ---------- Bedienelemente ----------
    excel_feld = ft.TextField(label="Rechnung (xlsx)", read_only=True, expand=True)
    kunde_auswahl = ft.Dropdown(
        label="Kunde",
        options=[ft.DropdownOption(key=k.kundennummer, text=f"{k.name} ({k.kundennummer})") for k in kunden],
        expand=True,
    )
    firma_auswahl = ft.Dropdown(
        label="Eigene Firma",
        options=[ft.DropdownOption(key=f.name, text=f.name) for f in firmen],
        value=einstellungen.get("gemerkte_firma"),
        expand=True,
    )
    merken = ft.Checkbox(label="merken", value="gemerkte_firma" in einstellungen)
    hinweis = ft.Text(color=ft.Colors.AMBER)
    status = ft.Text()
    erzeugen_knopf = ft.FilledButton("PDF erzeugen", icon=ft.Icons.PICTURE_AS_PDF, disabled=True)
    vorschau_knopf = ft.OutlinedButton("Vorschau", icon=ft.Icons.VISIBILITY, disabled=True)
    speichern_knopf = ft.OutlinedButton("Speichern unter", icon=ft.Icons.SAVE, disabled=True)
    archiv_knopf = ft.OutlinedButton("Archivieren", icon=ft.Icons.ARCHIVE, disabled=True)
    druck_knopf = ft.OutlinedButton("Drucken", icon=ft.Icons.PRINT, disabled=True)
    aktionen = (vorschau_knopf, speichern_knopf, archiv_knopf, druck_knopf)  # gelten nur für die erzeugte PDF
    mail_knopf = ft.OutlinedButton("Per Mail", icon=ft.Icons.MAIL, disabled=True, tooltip="kommt später")

    # ---------- Hilfen ----------
    def zeige(text: str, farbe=None) -> None:
        """Statuszeile setzen: grün = ok, rot = Fehler."""
        status.value, status.color = text, farbe
        page.update()

    def pruefe_knoepfe() -> None:
        """„PDF erzeugen“ nur, wenn Excel, Kunde und Firma gewählt sind."""
        erzeugen_knopf.disabled = not all([excel_feld.value, kunde_auswahl.value, firma_auswahl.value])

    def verwerfe_ergebnis() -> None:
        ergebnis.clear()
        status.value = ""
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
            excel["adressblock"] = r.adressblock
            if r.adressblock and (treffer := finde_kunde(kunden, r.adressblock[0])):
                kunde_auswahl.value = treffer.kundennummer
                zeige_adresshinweis()
            else:
                hinweis.value = "Kunde nicht gefunden – bitte anlegen"
        except RechnungsFehler as fehler:
            zeige(str(fehler), ft.Colors.RED)
        pruefe_knoepfe()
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
        nummer = ergebnis["rechnung"].nummer
        brutto = _euro(ergebnis["summen"].brutto)
        zeige(f"✔ {nummer} erzeugt · {brutto} EUR · EN 16931 geprüft", ft.Colors.GREEN)
        for knopf in aktionen:
            knopf.disabled = False
        vorschau(e)
        page.update()

    excel_knopf = ft.IconButton(ft.Icons.FOLDER_OPEN, tooltip="Excel wählen", on_click=excel_waehlen)
    kunde_auswahl.on_select = auswahl_geaendert
    firma_auswahl.on_select = auswahl_geaendert
    merken.on_change = auswahl_geaendert
    erzeugen_knopf.on_click = erzeugen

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
        ft.Row([excel_feld, excel_knopf]),
        kunde_auswahl,
        hinweis,
        ft.Row([firma_auswahl, merken]),
        ft.Row([erzeugen_knopf], alignment=ft.MainAxisAlignment.CENTER),
        ft.Row([status], alignment=ft.MainAxisAlignment.CENTER),
        ft.Row([*aktionen, mail_knopf],
               alignment=ft.MainAxisAlignment.CENTER, wrap=True),
    )
