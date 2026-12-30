# ZUGFeRD-Rechnung

Erzeugt aus einer Excel-Rechnung eine **ZUGFeRD-2.5.2-PDF im Profil EN 16931 („Comfort“)**. Das ist eine
PDF/A-3-Datei, die gleichzeitig ein lesbares Rechnungsbild und die maschinenlesbare XML (`factur-x.xml`)
enthält. Empfänger können sie wie eine normale PDF öffnen, ihre Buchhaltungssoftware liest die XML.

> **Stand:** Testversion mit Programmfenster (Flet): Excel wählen, Kunde/Firma, erzeugen, ansehen, speichern,
> archivieren, drucken, Stammdaten-Editor. Erzeugte Rechnungen sind mit dem Mustang-Validator geprüft (XML und PDF/A).
> Anleitung für Anwenderinnen: [`docs/Anleitung.html`](docs/Anleitung.html).

---

## Schnellstart

Voraussetzung ist [uv](https://docs.astral.sh/uv/). Python 3.13 lädt uv selbst.

```bash
uv sync
uv run zugferd            # Programmfenster
```

Unter Windows startet ein Doppelklick auf **`ZUGFeRD starten.bat`** dasselbe (richtet uv bei Bedarf ein).
Beim ersten Start lädt Flet sein Fensterprogramm nach (~140 MB, Internet nötig).

Stammdaten zum Ausprobieren: `beispieldaten/stammdaten/*.json` nach `~/.zugferd/` (Windows: `%APPDATA%\ZUGFeRD\`)
kopieren oder im Programm über ＋ anlegen. Eine ausgefüllte Excel liegt in `beispieldaten/rechnung_beispiel.xlsx`.

### Notfall: Kommandozeile

Falls das Fenster nicht startet, erzeugt derselbe Kern eine Rechnung auch ohne Oberfläche:

```bash
uv run zugferd-erzeugen beispieldaten/rechnung_beispiel.xlsx K-1001 rechnung.pdf --stammdaten beispieldaten/stammdaten
```

Argumente: Excel, Kundennummer, Ausgabedatei (wird überschrieben), optional `--stammdaten ORDNER`.
Verwendet wird die erste Firma aus `firmen.json`. Kein Archiv, kein Druck.

---|---|
| `xlsx` | Die Excel-Rechnung |
| `kundennummer` | Kundennummer aus `kunden.json` |
| `ausgabe` | Wohin die PDF geschrieben wird (wird überschrieben, falls vorhanden) |
| `--stammdaten ORDNER` | Ordner mit `firmen.json` / `kunden.json`. Ohne Angabe: `%APPDATA%\ZUGFeRD\` (Windows) bzw. `~/.zugferd/` |

Es wird immer die **erste** Firma aus `firmen.json` verwendet.

---

## Was das Programm macht

```
Excel ──► lese_rechnung ──► Rechnung ──► berechne ──► Summen
                                 │                       │
Stammdaten (JSON) ──► pruefe_vor_erzeugung              │
                                 ▼                       ▼
                         baue_xml (factur-x)      baue_pdf (fpdf2)
                                 └──────────┬────────────┘
                                            ▼
                         facturx.generate_from_binary  →  ZUGFeRD-PDF
                                            ▼
                                       _gegenprobe
```

1. **Excel einlesen** (`excel_import.py`): Die Kopfdaten werden über Stichwörter gefunden („Rechnungsnummer:“,
   der Wert steht in der Zelle rechts daneben). Die Positionen stehen unter der Kopfzeile mit „Artikelbezeichnung“
   und „Menge“ und reichen bis zum Endwort („Zwischensumme“, „Summe“, …).
2. **Prüfen** (`stammdaten.py`): Firma und Kunde (IBAN-Prüfsumme, USt-ID, Pflichtfelder, Handelsregister bei
   Auslandskunden) sowie die USt-ID aus der Excel. Alle Probleme werden auf einmal gemeldet.
3. **Rechnen** (`berechnung.py`): Zeilenbeträge, Steuer je Satz und Summen, alles mit `Decimal` und
   kaufmännischer Rundung.
4. **XML bauen** (`erzeugen.py`, `baue_xml`): ein Dictionary mit den EN-16931-Feldnummern (BT-/BG-), daraus
   erzeugt factur-x die CII-XML und prüft sie gegen das XSD.
5. **PDF zeichnen** (`erzeugen.py`, `baue_pdf`): PDF/A-3B mit eingebetteter DejaVu-Schrift, Tabelle mit
   wiederholtem Kopf bei mehreren Seiten, Firmenfuß und „Seite x / y“.
6. **Zusammenfügen**: factur-x bettet die XML ein und setzt die PDF/A-3-Metadaten.
7. **Gegenprobe**: Die XML wird aus der fertigen PDF zurückgelesen. Nummer, Datum, Summen und Anzahl der
   Positionen müssen mit der sichtbaren Rechnung übereinstimmen, sonst entsteht keine Datei.

### Fachliche Regeln

| Regel | Umsetzung |
|---|---|
| Profil | EN 16931, Typcode 380 (Rechnung), Währung EUR, Zahlungsart 58 (SEPA-Überweisung) |
| Steuerfälle | `inland`: Kategorie **S** je Steuersatz. `ausland_nicht_steuerbar`: Kategorie **O**, nur 0 %, Befreiungsgrund `VATEX-EU-O` und Hinweistext |
| Rabatte | Eigene Position mit **negativer Menge** und positivem Preis (BR-27). Ein negativer Preis in der Excel wird automatisch umgedreht |
| Kategorie O | Keine USt-IDs in der XML (BR-O-02), Handelsregister als Kennung des Verkäufers (BR-CO-26) |
| Nicht unterstützt | Gutschriften (negative Summe), Reverse Charge (EU-Ausland, Kategorie AE), XRechnung (Behörden) |

---

## Daten

### Excel

Ein Tabellenblatt. Groß-/Kleinschreibung und ein Doppelpunkt am Ende sind egal.

| Stichwort | Pflicht | Wert |
|---|---|---|
| Rechnungsnummer | ja | Text oder Zahl |
| Rechnungsdatum | ja | Datum oder Text `TT.MM.JJJJ` |
| Leistungsdatum | ja | ein einzelner Tag (kein Zeitraum) |
| Projekt, Bestellung, Ust. ID | nein | Text |

Positionstabelle: Spalten **Artikelbezeichnung, Menge, Einheit, Preis/Einheit, USt. %**. Alternative
Überschriften („Beschreibung“, „Anzahl“, „ME“, „Einzelpreis“, „MwSt %“) gehen auch. Leere Zeilen werden
übersprungen, halb gefüllte Zeilen sind ein Fehler. Zahlen dürfen auch als Text mit deutschem Komma vorliegen
(`1.000,50`, `19 %`). Erlaubte Einheiten stehen in `src/zugferd/daten/einheiten.json`.

### Stammdaten

`firmen.json` und `kunden.json` (UTF-8). Muster liegen in [`beispieldaten/stammdaten/`](beispieldaten/stammdaten),
angelegt und bearbeitet werden sie im Programm (Stammdaten-Editor, siehe [Anleitung](docs/Anleitung.html#einrichten)).

---

## Entwicklung

```bash
uv run pytest                                 # alle Tests (~10 s)
uv run python spikes/pdf_vorschau.py          # sichtbare PDF bauen und öffnen
uv run python spikes/mustang_pruefung.py      # zwei Testrechnungen mit Mustang prüfen
```

### Tests

| Datei | Prüft |
|---|---|
| `test_excel_import.py` | Stichwörter, Positionen, Sonderfälle der Excel |
| `test_berechnung.py` | Summen wie Musterrechnung E05, Rundung, Steuerfall |
| `test_stammdaten.py` | Laden/Speichern, IBAN/USt-ID, Prüfung vor dem Erzeugen |
| `test_xml.py` | XML-Felder, Inland und Ausland |
| `test_pdf.py` | sichtbare Rechnung, Mehrseitigkeit, Kommandozeile, Gegenprobe |
| `test_konsistenz.py` | jede Angabe der eingebetteten XML steht auch sichtbar auf der PDF |
| `test_mustang.py` | echte Prüfung mit dem Mustang-Validator (wird übersprungen ohne Java/JAR) |

**Windows-.exe:** Bei jedem Push auf `main` baut GitHub Actions (`.github/workflows/windows.yml`) auf Windows:
Tests inklusive Mustang, dann `flet pack` (PyInstaller) und ein Selbsttest der fertigen `.exe`
(`ZUGFeRD-Rechnung.exe --selbsttest`, Exitcode 0 = alle Datendateien vorhanden). Download unter *Actions* → Lauf →
*Artifacts*. Lokal läuft derselbe Selbsttest mit `uv run python -m zugferd.selbsttest`.

**Mustang lokal:** Die JAR von [mustangproject.org](https://www.mustangproject.org/) nach `werkzeuge/` legen
(ist in `.gitignore`). Java wird automatisch gesucht, auch das mitgelieferte von PyCharm/Android Studio.
Die „Notices“ im Mustang-Bericht (BR-DE-…, PEPPOL-…) sind XRechnung-Regeln und betreffen uns nicht.

### Aufbau

```
src/zugferd/
  modell.py          Dataclasses: Rechnung, Position, Firma, Kunde, Summen …
  excel_import.py    Excel → Rechnung
  berechnung.py      Rechnung → Summen
  stammdaten.py      JSON laden/speichern, prüfen
  erzeugen.py        XML, PDF, Zusammenfügen, Kommandozeile
  daten/             einheiten.json, plz.csv, laender.json, DejaVu-Schriften (+ Lizenz)
  plz.py             PLZ → Ort, Ländernamen, Straßenvorschläge (OpenPLZ)
  ui/                Oberfläche (in Arbeit)
beispieldaten/       rechnung_vorlage.xlsx (leere Vorlage), rechnung_beispiel.xlsx (ausgefüllt),
                     stammdaten/ (Muster-JSON), alles fiktiv
docs/superpowers/    Design und Bauplan
spikes/              Hilfsskripte (Vorschau, Mustang-Prüfung)
skripte/             erzeugen plz.csv und laender.json neu
```

**Daten Dritter:** Postleitzahlen von [GeoNames](https://www.geonames.org/) (CC BY 4.0),
Straßenvorschläge online über [OpenPLZ API](https://www.openplzapi.org/), Schrift DejaVu (freie Lizenz).

Festgelegte Versionen: Python 3.13, factur-x 7.10, fpdf2 2.9.0, openpyxl 3.1.5, flet 1.1.4.

### Fahrplan

- [x] Excel einlesen, Berechnung, Stammdaten, XML, PDF, Mustang-Prüfung
- [x] Speichern, Archivieren (8 Jahre, schreibgeschützt), Drucken, Ansehen
- [x] Oberfläche mit Flet: Hauptfenster, Stammdaten-Editor, PLZ-/Länderdaten, helles/dunkles Design
- [x] Windows-Programm (.exe) über GitHub Actions – erster Lauf auf Windows steht aus
