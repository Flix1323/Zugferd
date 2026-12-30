"""ZUGFeRD-Rechnung: main() startet die Oberfläche."""


def main() -> None:
    import flet as ft  # erst hier, damit Kommandozeile und Tests Flet nicht laden

    from zugferd.ui import hauptfenster

    ft.run(hauptfenster.main)
