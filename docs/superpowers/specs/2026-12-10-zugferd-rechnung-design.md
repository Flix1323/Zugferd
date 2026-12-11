# ZUGFeRD-Rechnungserstellung aus Excel – Design

Stand: 2026-12-10

## 1. Zweck und Hintergrund

Eine Auftraggeberin schreibt ihre Rechnungen heute von Hand in einer Excel-Vorlage
(`vorlagen/Excel_vorlage_allgemein.xlsx`). Seit der E-Rechnungspflicht im B2B-Bereich
braucht sie Rechnungen, die neben der lesbaren PDF auch die strukturierten Daten
enthalten. Ein kleines Desktop-Programm soll aus der ausgefüllten Excel eine
**ZUGFeRD-PDF (ZUGFeRD 2.5.2, Profil EN 16931 / „Comfort“)** erzeugen und diese
speichern, archivieren und drucken. Ihr Arbeitsablauf soll sich dabei möglichst wenig ändern.

Der Entwickler baut das Programm selbst und lernt dabei Python. Er hat bisher wenig Python-Erfahrung.
Das Design soll daher überschaubar sein, aus einzeln testbaren Teilen bestehen und schnell
ein erstes funktionierendes Ergebnis liefern.

**Nutzerin:** genau eine Person an einem Windows-Rechner. Später sollen auch
andere Kunden (auch mit Mac/Linux) das Programm nutzen können, deshalb nur plattformneutrale
Bausteine, wo es ohne Mehraufwand geht.

## 2. Ziele, Nicht-Ziele, Anti-Ziele

**Ziele**
- Excel-Rechnung + gespeicherter Kunde + gespeicherte eigene Firma → gültige ZUGFeRD-PDF (EN 16931).
- Die Ausgabe besteht die Prüfung mit dem Mustang-Validator (Profil EN 16931) ohne Fehler (siehe 5.8).
- Einfache Oberfläche (Flet) mit drei Eingaben: Excel-Datei, Kunde, eigene Firma.
- Kunden und eigene Firmen über eine Eingabemaske anlegen/bearbeiten, mit Prüfung
  von IBAN, USt-ID, Pflichtfeldern; PLZ → Ort automatisch.
- Nach dem Erzeugen: **Speichern unter**, **Archivieren**, **Drucken**.

**Nicht-Ziele (vorerst)**
- Mailversand (SMTP und Standard-Mailprogramm). Kommt später, zuerst Windows.
- Mehrere Rechnungen pro Excel-Datei / Sammelläufe.
- Rabatte, Zuschläge, Versandkosten, Skonto als strukturierte Daten, Anzahlungen („bereits bezahlt“),
  Gutschriften/Rechnungskorrekturen (Typcode ≠ 380), Fremdwährungen, Profil EXTENDED.
- Rechnungen an Behörden: XRechnung, Leitweg-ID (die Auftraggeberin beliefert keine Behörden).
- Leistungszeiträume statt eines einzelnen Leistungsdatums.
- Steuerfälle außer Inland (`S`) und nicht steuerbarer Auslandsleistung (`O`), siehe 5.3a.
- Austausch von Stammdaten zwischen mehreren Rechnern/Nutzern.
- Volle Adress-Autovervollständigung über Online-Geodienste (Photon/Nominatim).

**Anti-Ziele (wäre ein Fehlschlag, auch wenn es technisch läuft)**
- Sichtbare PDF und eingebettete XML zeigen unterschiedliche Zahlen.
- Eine archivierte Rechnung wird still überschrieben oder verändert.
- Die Nutzerin muss JSON-Dateien von Hand bearbeiten.
- Kundendaten werden ohne Not an fremde Server geschickt.

## 3. Rahmenbedingungen

- **Python 3.13** (nicht 3.15: Für `lxml` und die Flet-Abhängigkeiten gibt es für 3.15 noch nicht
  alle fertigen Pakete). `.python-version` und `requires-python` im `pyproject.toml` entsprechend anpassen.
- Paketverwaltung mit `uv`, Projektlayout `src/zugferd/` (uv_build, Einstiegspunkt `zugferd:main`).
- Abhängigkeiten mit fester Version: `flet==1.1.4`, `factur-x==7.10`, `fpdf2==2.9.0`, `openpyxl==3.1.5`.
  Flet ändert sich oft, Versionswechsel nur bewusst.
- Die Windows-`.exe` muss **auf Windows** gebaut werden (Windows-Rechner, VM oder GitHub Actions).
- Referenzunterlagen liegen in `vorlagen/referenzen/`:
  - `E05_01_Einfach.xml` / `_fx.pdf`: offizielle EN-16931-Musterrechnung, **Zielbild für unsere XML**
  - `6_ZUGFeRD_2.5.2_Technischer_Anhang_Profil_EN16931.pdf`: Feldbeschreibungen
  - `1_FACTUR-X 1.09.2 - EN FR.xlsx`: Feldliste mit BT-Nummern und Kardinalitäten
  - `2_EN16931 code lists … .xlsx`: Codelisten (Einheiten, Länder, Steuerkategorien)
- Die BITKOM-Broschüre (`vorlagen/140916-Broschuere-Zugferd.pdf`) beschreibt ZUGFeRD 1.0 (2014).
  Sie dient nur noch als Vorbild für das Rechnungslayout, nicht als Datenstandard.

## 4. Betrachtete Ansätze

### Oberfläche
| Ansatz | Bewertung |
|---|---|
| **Flet** (gewählt) | Modernste Optik, reines Python. Der Entwickler hat beide Demos verglichen (`spikes/`) und Flet gewählt, auch als Lernaufgabe. Nachteil: API ändert sich oft → Version festnageln. |
| CustomTkinter | Einfacher, kleiner, aber weniger ansprechend. |
| Zweite Sprache fürs Frontend (Tauri/Electron/C#) | Verworfen: zwei Werkzeugketten, Schnittstelle zwischen Oberfläche und Python, eingebettetes Python verpacken – zu viel für ein Fenster mit wenigen Knöpfen. |

### Wer erzeugt die sichtbare PDF?
| Ansatz | Bewertung |
|---|---|
| **Programm zeichnet die PDF selbst** (gewählt) | Ansicht und XML stammen garantiert aus denselben Daten; läuft ohne Excel auf jedem System. |
| Excel druckt die Vorlage als PDF | Verworfen: braucht installiertes Excel/LibreOffice; Ansicht und Daten können auseinanderlaufen (z. B. die Vorlage rechnet nur mit einem Steuersatz). |

### XML erzeugen und einbetten
| Ansatz | Bewertung |
|---|---|
| **`factur-x` 7.10** (gewählt) | Erzeugt CII-XML aus einem Dictionary, prüft gegen das mitgelieferte Factur-X-1.09-Schema (= ZUGFeRD 2.5), bettet in die PDF ein und setzt die PDF/A-3-Metadaten. Bringt `python-stdnum` mit (IBAN-/USt-ID-Prüfung). |
| `drafthorse` | Verworfen: liefert nur Factur-X 1.0.07 (ZUGFeRD 2.3) mit. |
| XML von Hand mit `lxml` | Verworfen: viel Handarbeit ohne Gewinn. |

### Sichtbare PDF zeichnen
| Ansatz | Bewertung |
|---|---|
| **fpdf2** (gewählt) | Reines Python, Tabellen-API, Schriften einbetten, Farbprofil (Output Intent) setzen → PDF/A-tauglich; problemlos als `.exe` verpackbar. |
| WeasyPrint | Verworfen: HTML/CSS wäre angenehm, braucht aber GTK/Pango → auf Windows mühsam zu verpacken. |
| ReportLab | Verworfen: PDF/A nur in der kommerziellen Version. |

### Felder in der Excel finden
| Ansatz | Bewertung |
|---|---|
| **Stichwörter** (gewählt, Idee des Entwicklers) | Robust gegen eingefügte Zeilen; Vorlage bleibt unverändert. Entspricht dem Prinzip aus der Broschüre („einmalig festlegen, wo welche Daten stehen“). |
| Feste Zellen | Verworfen: bricht bei jeder eingefügten Zeile. |
| Benannte Zellen / Excel-Tabellen | Verworfen: erfordert Umbau der Vorlage, die mit der Auftraggeberin abgestimmt ist. |

### Empfängeradresse
| Ansatz | Bewertung |
|---|---|
| **Gespeicherte Kunden (Kunden-JSON) + Auswahl in der Oberfläche** (gewählt) | Saubere getrennte Adressfelder, kein Abtippen. Der Excel-Adressblock dient nur zum Vorschlagen/Vorausfüllen. |
| Feste Zeilen A4:A8 lesen | Nur als Hilfe zum Vorausfüllen eines neuen Kunden. |

### Adress-Hilfe in der Eingabemaske
| Ansatz | Bewertung |
|---|---|
| **A: PLZ → Ort offline + B: Straßenvorschläge über OpenPLZ, wenn online** (gewählt) | Funktioniert immer offline; online nur PLZ und Straßenanfang übertragen. |
| C: Volle Adresssuche (Photon/Nominatim) | Verworfen: Kundendaten an fremde Server, Nutzungsgrenzen; Nominatim verbietet Autovervollständigung. |

## 5. Festgelegte Entscheidungen

### 5.1 Ablauf
1. Nutzerin wählt die Excel-Datei.
2. Programm liest Kopfdaten und Positionen, schlägt anhand des Namens in A4 einen gespeicherten
   Kunden vor. Gibt es keinen Treffer, bietet es an, einen neuen Kunden anzulegen (Formular vorausgefüllt aus A4:A8).
3. Eigene Firma: Vorschlag (zuletzt verwendete). Mit Haken **„merken“** ist sie beim nächsten Start
   vorausgewählt.
4. „PDF erzeugen“ → Berechnung → XML → sichtbare PDF → Einbetten → Schema-Prüfung → Erfolgs- oder Fehlermeldung.
5. Danach: **Speichern unter …** (Speicherdialog von Flet), **Archivieren**, **Drucken**.
   **Per Mail** ist sichtbar, aber deaktiviert („kommt später“).

Oberfläche (Skizze):
```
┌ ZUGFeRD-Rechnung ──────────────────────────────────────┐
│ Rechnung (xlsx):  [ rechnung_042.xlsx          ] [📂]  │
│ Kunde:            [ XXX AG – Musterhausen    ▾] [＋][✎] │
│ Eigene Firma:     [ XXL GmbH                 ▾] [＋][✎] │
│                   [✓] merken                           │
│                  [ PDF erzeugen ]                      │
│ ✔ RE-2026-042 erzeugt · EN 16931 · geprüft             │
│  [ Speichern unter ] [ Archivieren ] [ Drucken ] [ Mail ]│
└────────────────────────────────────────────────────────┘
```

### 5.2 Excel einlesen (Stichwort-Regeln)
Die Excel liefert nur, was sich pro Rechnung ändert: **Kopfdaten und Positionen**.
Absender- und Bankdaten in der Excel (Zeile 3, Fußbereich) werden **nicht** gelesen. Sie kommen aus der Firmen-JSON.

- Das erste sichtbare Arbeitsblatt wird gelesen.
- **Normalisierung** vor dem Vergleich: Kleinschreibung, Leerzeichen am Rand und abschließenden `:` entfernen.
- Pro Feld eine Liste erlaubter Stichwörter (Aliase), z. B. `rechnungsnummer`, `rechnungsnr`, `re-nr`.
- **Der Wert steht in der Zelle direkt rechts neben dem Stichwort.** Ist sie leer, ist das bei
  Pflichtfeldern ein Fehler. Es wird **nicht** weiter nach rechts gesucht.
- Datumswerte: echtes Excel-Datum oder Text `TT.MM.JJJJ`. Beides wird akzeptiert.

| Stichwort (Vorlage) | Feld | BT | Pflicht |
|---|---|---|---|
| Rechnungsnummer | Rechnungsnummer | BT-1 | ja |
| Rechnungsdatum | Rechnungsdatum | BT-2 | ja |
| Leistungsdatum | Leistungs-/Lieferdatum, **immer ein einzelner Tag** (so in allen Beispielen der Auftraggeberin). Ein Zeitraum („01.10.–31.10.“, „Oktober 2026“) → verständliche Fehlermeldung; Abrechnungszeiträume (BG-14) sind ein Nicht-Ziel | BT-72 | ja (§ 14 UStG) |
| Bestellung | Bestellnummer des Käufers | BT-13 | nein |
| Projekt | Projektreferenz | BT-11 | nein |
| Ust. ID | USt-ID des Käufers (überschreibt den Wert aus der Kunden-JSON, falls gefüllt) | BT-48 | nein |

**Positionen:**
- Zeile mit der Spaltenüberschrift „Artikelbezeichnung“ suchen.
- Die Spalten über ihre Überschriften zuordnen: Artikelbezeichnung, Menge, Einheit, Preis/Einheit, USt. %.
- Darunter Zeile für Zeile lesen bis zu einer Zeile, deren erste Zelle mit einem **Endwort** beginnt
  (`zwischensumme`, `rechnungssumme`, `rechnungsumme`, `summe`, `gesamt`).
- **Komplett leere Zeilen** dazwischen werden übersprungen (keine Position geht verloren).
  Eine **teilweise** gefüllte Zeile (z. B. Bezeichnung ohne Menge) ist ein Fehler.
- Kein Endwort bis zum Blattende → Fehler „Ende der Positionstabelle nicht gefunden“.
- Spaltenüberschriften mit Aliasen (z. B. „Artikelbezeichnung“/„Bezeichnung“/„Beschreibung“); die Kopfzeile gilt nur, wenn in derselben Zeile auch „Menge“ steht.
- Die Spalte „Betrag“ und der gesamte Summenblock der Excel werden **ignoriert**. Das Programm rechnet selbst (5.3).
- Positionsnummern vergibt das Programm (1, 2, 3 …).

| Spalte | BT |
|---|---|
| Artikelbezeichnung | BT-153 |
| Menge | BT-129 |
| Einheit (über `einheiten.json`, z. B. `Stk.` → `H87`, `Std.` → `HUR`) | BT-130 |
| Preis/Einheit (netto) | BT-146 |
| USt. % | BT-152, Kategorie `S` (Standard) bzw. `O` bei Auslandskunden, siehe 5.3a |

Unbekannte Einheit → verständliche Fehlermeldung mit dem Hinweis, sie in `einheiten.json` zu ergänzen.

**Rabatte als negative Positionen:** Die Auftraggeberin rechnet Rabatte als eigene Position mit negativem Betrag ab. Das bleibt so.
- Regel **BR-27**: Der Preis pro Einheit (BT-146) darf nicht negativ sein. Ist der Preis in der Excel negativ,
  dreht der Import **die Vorzeichen von Menge und Preis um**. Aus `1 × −50,00` wird `−1 × 50,00`, der Zeilenbetrag bleibt gleich.
  `−3 × 10,00` (negative Menge, positiver Preis) ist bereits gültig und bleibt unverändert.
  Menge **und** Preis negativ → Fehler (fast sicher ein Tippfehler, ergäbe einen positiven Betrag).
- Die Rabattzeile trägt den Steuersatz der Ware, auf die sie sich bezieht (wie jede Zeile aus „USt. %“). Dadurch mindert sie die Steuer dieses Satzes.
- Die sichtbare PDF zeigt die Rabattzeile mit negativem Betrag.
- Ergibt die **gesamte Rechnung** einen Nettobetrag < 0 → Fehler („Gutschriften werden nicht unterstützt“).
- Strukturierte Nachlässe auf Rechnungsebene (BG-20) werden nicht verwendet.

**Hinweis für die Auftraggeberin (kein Programmteil):** Die Excel-Summenformeln (`SUM(E16:E19)`)
und der einzelne Steuersatz in B24 sind nur noch Anzeige in Excel. Maßgeblich ist, was das Programm rechnet.

### 5.3 Berechnung
- Alle Beträge als `decimal.Decimal`, niemals `float`. Rundung `ROUND_HALF_UP` auf 2 Stellen.
- Zeilennetto = Menge × Preis, auf 2 Stellen gerundet.
- Steueraufschlüsselung pro Steuersatz: Basis = Summe der Zeilennetto dieses Satzes, Steuer = Basis × Satz, gerundet.
- Summen: Netto = Summe Zeilennetto; Steuer gesamt = Summe der Steuer pro Satz; Brutto = Netto + Steuer;
  Zahlbetrag = Brutto.
- Diese Regeln entsprechen den Validierungsregeln von EN 16931 (BR-CO-…). Prüfen gegen `E05_01_Einfach.xml`.

### 5.3a Steuerfall: Inland oder nicht steuerbare Auslandsleistung
Ein Kunde der Auftraggeberin sitzt im Nicht-EU-Ausland und erhält **Dienstleistungen**. Diese sind in Deutschland
**nicht steuerbar** (EN-16931-Kategorie `O`, „Not subject to VAT“). Die Steuerkategorie hängt **am Kunden**, nicht an der Excel:

- Der Kunde hat das Feld **`steuerfall`**: `inland` (Standard) oder `ausland_nicht_steuerbar`.
- Die Excel bleibt unverändert. Die Auftraggeberin trägt bei solchen Kunden in „USt. %“ weiter `0` ein.
- **Plausibilitätsprüfung beim Erzeugen** (Fehler statt PDF):
  - Kunde `inland` und eine Position mit 0 % → Fehler („0 % nur bei Auslandskunden“).
  - Kunde `ausland_nicht_steuerbar` und eine Position ≠ 0 % → Fehler. Nach BR-O darf eine Rechnung mit Kategorie `O` keine anderen Kategorien enthalten.
- **XML bei `ausland_nicht_steuerbar`** (Regeln BR-O-…):
  - Alle Positionen Kategorie `O`, **ohne** Steuersatz (BT-152 entfällt).
  - Genau eine Steueraufschlüsselung: Kategorie `O`, Steuer 0,00, Befreiungsgrund-Code `VATEX-EU-O` (BT-121) und Befreiungstext (BT-120).
  - **Keine USt-IDs in der XML**, weder die des Verkäufers (BT-31) noch die des Käufers (BT-48). Das verlangt BR-O-02.
    Damit der Verkäufer trotzdem identifizierbar bleibt (BR-CO-26), wird die **Handelsregisternummer als BT-30** übergeben.
    Die Handelsregisternummer ist deshalb in den Firmendaten Pflicht, sobald ein solcher Kunde verwendet wird.
- **Sichtbare PDF:** Der Befreiungstext steht gut sichtbar unter den Summen. Statt „zzgl. Umsatzsteuer“ steht eine Zeile „Umsatzsteuer: 0,00 (nicht steuerbar)“.
- **Befreiungstext:** Er wird pro Firma in den Stammdaten gepflegt (Feld `hinweis_nicht_steuerbar`). Vorbelegung:
  „Nicht im Inland steuerbare Leistung.“ Den genauen Wortlaut stimmt die Auftraggeberin mit ihrer Steuerberatung ab.
- Weitere Steuerfälle (EU-Reverse-Charge `AE`, innergemeinschaftliche Lieferung `K`, Ausfuhr von Waren `G`,
  Kleinunternehmer `E`) sind ein Nicht-Ziel. Das Feld `steuerfall` lässt sich später um weitere Werte erweitern.

### 5.4 Stammdaten
Speicherort: `%APPDATA%\ZUGFeRD\` (Windows), sonst `~/.zugferd/`. Dateien:
- `firmen.json`: Liste eigener Firmen
- `kunden.json`: Liste Kunden
- `einstellungen.json`: gemerkte Firma, Archivordner

**Eigene Firma (Absender):**
- Name (BT-27)
- Straße, PLZ, Ort, Land (BG-5)
- USt-ID (BT-31) und/oder Steuernummer (BT-32), mindestens eins davon Pflicht
- Handelsregister, Geschäftsführer (als Hinweis BT-22 mit Code `REG`, wie im Muster). Die Handelsregisternummer wird zusätzlich als BT-30 übergeben (siehe 5.3a).
- Hinweistext für nicht steuerbare Auslandsleistungen (`hinweis_nicht_steuerbar`, siehe 5.3a)
- Telefon, E-Mail, Web
- Bankname, IBAN (BT-84), BIC
- Standard-Zahlungsbedingungen (Text, BT-20)
- Zahlungsziel in Tagen (für das Fälligkeitsdatum BT-9)
- Rechnungsnummer-Präfix ist **kein** Teil (die Nummer kommt aus der Excel)

**Kunde (Empfänger):**
- Kundennummer (BT-46)
- Name (BT-44)
- Ansprechpartner
- Straße, PLZ, Ort, Land (BG-8)
- USt-ID (BT-48)
- Steuerfall: `inland` | `ausland_nicht_steuerbar` (Auswahl in der Maske, siehe 5.3a)
- E-Mail (für den späteren Versand)

**Eingabemaske (ein Formular-Dialog für beide Arten):**
- Pflichtfelder markiert, Speichern erst, wenn alles gültig ist.
- IBAN: Länge pro Land + Prüfsumme (Modulo 97) über `stdnum.iban`.
- USt-ID: Format/Prüfziffer über `stdnum` (z. B. `stdnum.de.vat`, für andere EU-Länder `stdnum.eu.vat`).
- Land: Auswahlliste aus `laender.json` (deutsche Namen + ISO-Code). Deutschland, Österreich, Schweiz oben; Vorbelegung Deutschland.
- PLZ → Ort aus `plz.csv` (DE, AT, CH, LI, Quelle GeoNames, Lizenz CC BY 4.0, Quellenangabe nötig).
  Passt eine PLZ zu mehreren Orten oder Ländern, erscheint eine Auswahl, die Ort und Land setzt.
- Straße: Vorschläge über die OpenPLZ-API zur gewählten PLZ, nur wenn online. Ohne Netz bleibt es ein normales Textfeld ohne Fehlermeldung.

**Reihenfolge:** Zuerst werden die JSON-Dateien von Hand als Testdaten angelegt. Die Maske kommt später (Schritt 5) und schreibt dieselben Dateien.

### 5.5 XML (EN 16931)
- Erzeugung mit `facturx.generate_xml(...)`, Level `en16931`, `check_xsd=True`.
- Fest gesetzt: Typcode `380` (Rechnung), Währung `EUR`, Zahlungsart `58` (SEPA-Überweisung, sobald IBAN vorhanden).
- Fälligkeitsdatum BT-9 = Rechnungsdatum + Zahlungsziel der Firma. Zahlungsbedingungen-Text BT-20 aus der Firma.
- Zielstruktur: `vorlagen/referenzen/E05_01_Einfach.xml`.

### 5.6 Sichtbare PDF
- fpdf2, Layout nach der Excel-Vorlage:
  - Absenderzeile
  - Empfängerblock
  - „Rechnung“ mit Kopfdaten
  - Positionstabelle
  - Summen mit **Steuer pro Satz**
  - Zahlungsinformationen
  - Bank-/Steuerinformationen
  - Firmenfuß
- Mehrseitig, falls die Positionen nicht auf eine Seite passen: Tabellenkopf auf jeder Seite wiederholen, Seitenzahl.
- PDF/A-Tauglichkeit: eingebettete TrueType-Schrift (frei lizenziert, liegt in `daten/`), sRGB-Output-Intent.
  Die PDF/A-3-Metadaten und der Anhang `factur-x.xml` kommen über `facturx.generate_from_binary(...)`.
- Die sichtbaren Zahlen kommen aus **demselben** Berechnungsergebnis wie die XML.

### 5.7 Speichern, Archivieren, Drucken
- **Speichern unter:** Flet-Speicherdialog, Vorschlag `RE-<Nummer>_<Kunde>.pdf`.
- **Archivieren:** `<Archivordner>/<Jahr>/RE-<Nummer>_<Kunde>.pdf`. Den Archivordner wählt man einmal, er wird in `einstellungen.json` gespeichert.
  - Existiert die Rechnungsnummer im Archiv schon, bricht das Programm mit einer Fehlermeldung ab. Es **überschreibt nie** und legt keine neue Version an.
  - Nach dem Ablegen wird die Datei schreibgeschützt.
  - Eine Zeile in `<Archivordner>/archiv.csv`: Rechnungsnummer, Rechnungsdatum, Kunde, Bruttobetrag, Archivierungszeitpunkt, SHA-256 der Datei.
- **Drucken:** Windows `os.startfile(pfad, "print")` (Standard-PDF-Programm). Mac/Linux später über `lp`.
- **Rechtlicher Rahmen** (Recherche, keine Steuerberatung):
  - Aufbewahrung 8 Jahre (seit 2025), elektronisch im Original.
  - Maßgeblich ist der XML-Teil.
  - Unveränderbarkeit, Vollständigkeit und Auffindbarkeit müssen gewährleistet sein.
  - Ein Dateiordner ist nicht „revisionssicher“ im strengen Sinn. Die Auftraggeberin klärt mit ihrer Steuerberatung, ob die Ablage so ihrer Verfahrensdokumentation genügt.

### 5.8 Prüfung (Validierung)
- Im Programm: Schema-Prüfung durch `factur-x` bei jeder Erzeugung. Bei Fehlern gibt es keine PDF, sondern eine Fehlermeldung.
- Beim Entwickeln/Testen: vollständige Prüfung (Schema + Geschäftsregeln + PDF/A) mit dem **Mustang-Validator**
  (Java-Kommandozeile). Er läuft nur auf dem Entwicklerrechner und wird nicht ausgeliefert.
- **Maßstab für „gültig“:** Mustang im Profil EN 16931 ohne Fehler. Die zusätzlichen deutschen XRechnung-Regeln
  (BR-DE-…, z. B. Leitweg-ID, Pflicht-Kontaktdaten) gelten **nicht**, weil die Auftraggeberin keine Behörden beliefert.
- Testfälle, mindestens:
  - eine Inlandsrechnung mit 7 % und 19 % **und einer Rabattzeile mit negativem Preis**
  - eine Rechnung an einen Kunden mit `ausland_nicht_steuerbar`

### 5.9 Code-Aufbau
```
src/zugferd/
  __init__.py       main(): startet die Oberfläche
  modell.py         Dataclasses: Rechnung, Position, Partei, Adresse, Summen
  excel_import.py   Excel → Rechnung (Kopf + Positionen)
  berechnung.py     Zeilenbeträge, Steuer pro Satz, Summen
  stammdaten.py     JSON laden/speichern, Prüfung (IBAN, USt-ID, Pflichtfelder), Speicherort
  plz.py            PLZ → Ort offline, Straßenvorschläge über OpenPLZ
  erzeugen.py       Rechnung → XML (factur-x) + PDF (fpdf2) → ZUGFeRD-PDF
  ablage.py         Speichern, Archiv, Drucken
  ui/
    hauptfenster.py
    stammdaten_dialog.py
  daten/            plz.csv, laender.json, einheiten.json, Schriftart
tests/
```
**Regel:** Nur `ui/` kennt Flet. Die Oberfläche ruft eine Funktion in der Art von
`erzeuge(xlsx_pfad, kunde, firma) -> bytes` auf. Alle anderen Module lassen sich ohne Oberfläche testen.

### 5.10 Reihenfolge
0. Python auf 3.13 umstellen, Abhängigkeiten mit fester Version hinzufügen.
1. Excel → Rechnung (Test mit der Vorlage).
2. Berechnung + XML (Vergleich mit E05).
3. PDF + Einbetten → **erste echte ZUGFeRD-Datei**, per Kommandozeile, Mustang-Prüfung fehlerfrei.
4. Hauptfenster mit Hand-JSON, Speichern/Archivieren/Drucken.
5. Stammdaten-Maske (Prüfungen, Länder, PLZ → Ort, dann Straßen).
6. Windows-`.exe` bauen (auf Windows).
7. Später: Mail (SMTP bzw. Outlook), Stammdaten-Austausch.

## 6. Dem Builder überlassen
- Genaues Aussehen der PDF (Schrift, Abstände, Logo ja/nein) im Rahmen „wie die Excel-Vorlage“.
- Genaues Aussehen der Flet-Oberfläche im Rahmen der Skizze.
- Aufteilung innerhalb der Module, Namen von Funktionen und Klassen.
- Testwerkzeug (`pytest` oder einfache `assert`-Skripte).
- Format von `plz.csv` und wie sie aus dem GeoNames-Datensatz erzeugt wird.
- Ob `.exe` über `flet build windows` oder `flet pack` (PyInstaller).
