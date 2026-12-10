# /// script
# requires-python = ">=3.12,<3.15"
# dependencies = ["flet[all]==1.1.4"]
# ///
# Wegwerf-Demo zum Vergleichen. Start: uv run spikes/demo_flet.py
from pathlib import Path

import flet as ft


def erzeuge_rechnung(xlsx: str, json: str) -> str:
    # Platzhalter fürs spätere Backend
    return str(Path(xlsx).with_suffix(".pdf"))


async def main(page: ft.Page):
    page.title = "ZUGFeRD-Rechnung"
    page.window.width, page.window.height = 600, 360
    page.theme_mode = ft.ThemeMode.SYSTEM
    page.padding = 24

    picker = ft.FilePicker()
    page.services.append(picker)
    status = ft.Text()

    def datei_feld(label, endung):
        feld = ft.TextField(label=label, read_only=True, expand=True)

        async def waehlen(e):
            dateien = await picker.pick_files(allowed_extensions=[endung])
            if dateien:
                feld.value = dateien[0].path
                page.update()

        return ft.Row([feld, ft.IconButton(ft.Icons.FOLDER_OPEN, on_click=waehlen)])

    xlsx_zeile = datei_feld("Rechnungsdatei (xlsx)", "xlsx")
    json_zeile = datei_feld("Stammdaten (json)", "json")

    def erzeugen(e):
        xlsx = xlsx_zeile.controls[0].value
        if not xlsx:
            status.value, status.color = "Bitte zuerst eine xlsx-Datei wählen.", ft.Colors.ORANGE
        else:
            pdf = erzeuge_rechnung(xlsx, json_zeile.controls[0].value)
            status.value, status.color = f"✔ {Path(pdf).name} erzeugt", ft.Colors.GREEN
        page.update()

    def aktion(text, icon):
        def klick(e):
            status.value, status.color = f"{text} …", None
            page.update()
        return ft.OutlinedButton(text, icon=icon, on_click=klick)

    page.add(
        xlsx_zeile,
        json_zeile,
        ft.Row([ft.FilledButton("PDF erzeugen", icon=ft.Icons.PICTURE_AS_PDF, on_click=erzeugen)],
               alignment=ft.MainAxisAlignment.CENTER),
        ft.Row([status], alignment=ft.MainAxisAlignment.CENTER),
        ft.Row([aktion("Archivieren", ft.Icons.ARCHIVE),
                aktion("Drucken", ft.Icons.PRINT),
                aktion("Per Mail", ft.Icons.MAIL)],
               alignment=ft.MainAxisAlignment.CENTER),
    )


ft.run(main)
