# /// script
# requires-python = ">=3.12,<3.15"
# dependencies = ["customtkinter==6.0.0"]
# ///
# Wegwerf-Demo zum Vergleichen. Start: uv run spikes/demo_customtkinter.py
from pathlib import Path
from tkinter import filedialog

import customtkinter as ctk

ctk.set_appearance_mode("system")  # "light" / "dark" zum Ausprobieren


def erzeuge_rechnung(xlsx: str, json: str) -> str:
    # Platzhalter fürs spätere Backend
    return str(Path(xlsx).with_suffix(".pdf"))


class App(ctk.CTk):
    def __init__(self):
        super().__init__()
        self.title("ZUGFeRD-Rechnung")
        self.geometry("560x300")
        self.grid_columnconfigure(1, weight=1)

        self.xlsx = self._datei_zeile(0, "Rechnungsdatei (xlsx)", [("Excel", "*.xlsx")])
        self.json = self._datei_zeile(1, "Stammdaten (json)", [("JSON", "*.json")])

        ctk.CTkButton(self, text="PDF erzeugen", height=40, command=self.erzeugen).grid(
            row=2, column=0, columnspan=3, pady=16)
        self.status = ctk.CTkLabel(self, text="")
        self.status.grid(row=3, column=0, columnspan=3)

        aktionen = ctk.CTkFrame(self, fg_color="transparent")
        aktionen.grid(row=4, column=0, columnspan=3, pady=12)
        for text in ("Archivieren", "Drucken", "Per Mail"):
            ctk.CTkButton(aktionen, text=text, fg_color="transparent", border_width=1,
                          command=lambda t=text: self.status.configure(text=f"{t} …")
                          ).pack(side="left", padx=6)

    def _datei_zeile(self, row, label, typen):
        ctk.CTkLabel(self, text=label).grid(row=row, column=0, padx=12, pady=8, sticky="w")
        feld = ctk.CTkEntry(self)
        feld.grid(row=row, column=1, sticky="ew")

        def waehlen():
            pfad = filedialog.askopenfilename(filetypes=typen)
            if pfad:
                feld.delete(0, "end")
                feld.insert(0, pfad)

        ctk.CTkButton(self, text="…", width=40, command=waehlen).grid(row=row, column=2, padx=12)
        return feld

    def erzeugen(self):
        if not self.xlsx.get():
            self.status.configure(text="Bitte zuerst eine xlsx-Datei wählen.", text_color="orange")
            return
        pdf = erzeuge_rechnung(self.xlsx.get(), self.json.get())
        self.status.configure(text=f"✔ {Path(pdf).name} erzeugt", text_color="green")


App().mainloop()
