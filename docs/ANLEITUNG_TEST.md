# Testanleitung: ZUGFeRD-Rechnungen erzeugen

Diese Version erzeugt aus Ihrer Excel-Rechnung eine **ZUGFeRD-PDF**: eine normale PDF zum Ansehen und Drucken,
in der zusätzlich die Rechnungsdaten für die Buchhaltungssoftware des Empfängers stecken (E-Rechnung nach EN 16931).

Die Bedienoberfläche ist noch in Arbeit. In dieser Testversion starten Sie das Programm über einen Befehl in der
**PowerShell**. Das klingt technischer, als es ist: Sie kopieren einen Befehl, passen die Dateinamen an und
drücken Enter.

**Worum es beim Test geht:** Stimmen die Rechnungen inhaltlich und optisch? Sind Fehlermeldungen verständlich?
Funktionieren Ihre echten Excel-Rechnungen?

---

## 1. Einmalig einrichten (ca. 10 Minuten)

### 1.1 Ordner entpacken

Entpacken Sie die ZIP-Datei zum Beispiel nach `C:\ZUGFeRD`.

### 1.2 uv installieren

uv ist ein kleines Werkzeug, das Python und alle benötigten Bausteine automatisch einrichtet.

1. Startmenü öffnen, **PowerShell** eingeben, öffnen.
2. Diesen Befehl einfügen (Rechtsklick fügt ein) und Enter drücken:
   ```powershell
   powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
   ```
3. PowerShell **schließen und neu öffnen**.

### 1.3 Programm vorbereiten

In der PowerShell in den Ordner wechseln und einrichten:

```powershell
cd C:\ZUGFeRD
uv sync
```

Beim ersten Mal lädt uv Python und die Bausteine herunter, das dauert ein bis zwei Minuten. Danach nicht mehr.

### 1.4 Erster Test mit den Beispieldaten

```powershell
uv run zugferd-erzeugen beispieldaten\rechnung_beispiel.xlsx K-1001 test.pdf --stammdaten beispieldaten\stammdaten
```

Erscheint `test.pdf geschrieben (9.327,22 EUR)`, funktioniert alles. Öffnen Sie `C:\ZUGFeRD\test.pdf`.

> **Tipp:** Jede neue PowerShell startet woanders. Beginnen Sie deshalb immer mit `cd C:\ZUGFeRD`.
> Mit der Pfeiltaste ↑ holen Sie den letzten Befehl zurück und müssen ihn nicht neu tippen.

---

## 2. Stammdaten anlegen

Ihre Firmendaten und Ihre Kunden stehen in zwei Textdateien. Später gibt es dafür ein Eingabefenster, für den Test
bearbeiten Sie die Dateien direkt.

1. Kopieren Sie den Ordner `beispieldaten\stammdaten` nach `C:\ZUGFeRD\meine_stammdaten`.
2. Öffnen Sie `firmen.json` und `kunden.json` mit dem **Editor** (Rechtsklick → Öffnen mit → Editor).
3. Ändern Sie die Werte, **nicht** die Namen links vom Doppelpunkt.
4. Speichern. Der Editor speichert automatisch richtig (UTF-8), Umlaute sind kein Problem.

### Schreibregeln

- Texte stehen in Anführungszeichen: `"name": "Muster GmbH"`
- Leer bleiben kann ein Feld als `null` (ohne Anführungszeichen) oder als `""`.
- `zahlungsziel_tage` ist eine Zahl **ohne** Anführungszeichen: `"zahlungsziel_tage": 14`
- Zwischen zwei Einträgen steht ein Komma, nach dem letzten Eintrag einer Gruppe **keins**.
- Ein Anführungszeichen im Text schreiben Sie als `\"`.

### firmen.json: Ihre Firma

Es wird immer die **erste** Firma in der Datei verwendet.

| Feld | Bedeutung | Pflicht |
|---|---|---|
| `name` | Firmenname | ja |
| `adresse` → `strasse`, `plz`, `ort` | Anschrift | ja |
| `adresse` → `land` | Ländercode, für Deutschland `"DE"` | ja |
| `iban` | IBAN, Leerzeichen erlaubt. Die Prüfsumme wird kontrolliert | ja |
| `bankname`, `bic` | Bank | nein |
| `ust_id` | Ihre USt-IdNr., z. B. `"DE123456788"` | USt-ID **oder** Steuernummer |
| `steuernummer` | Ihre Steuernummer | USt-ID **oder** Steuernummer |
| `handelsregister` | z. B. `"HRB 12345 · Amtsgericht Musterstadt"` | Pflicht, sobald Sie an Auslandskunden schreiben |
| `geschaeftsfuehrer` | erscheint im Fuß der Rechnung | nein |
| `telefon`, `email`, `web` | erscheinen im Fuß der Rechnung | nein |
| `zahlungsbedingungen` | Text unter den Summen | nein |
| `zahlungsziel_tage` | Tage bis zur Fälligkeit, daraus wird „Zahlbar bis …“ | Standard 14 |
| `hinweis_nicht_steuerbar` | Text für Auslandsrechnungen (siehe unten) | Standardtext vorhanden |

### kunden.json: Ihre Kunden

| Feld | Bedeutung | Pflicht |
|---|---|---|
| `kundennummer` | Damit wählen Sie den Kunden beim Erzeugen aus, z. B. `"K-1001"` | ja |
| `name` | Firmenname des Kunden | ja |
| `adresse` | wie bei der Firma; Land z. B. `"CH"` für die Schweiz | ja |
| `ansprechpartner` | erscheint in der Anschrift | nein |
| `ust_id` | USt-IdNr. des Kunden (wird nur bei Inlandskunden geprüft) | nein |
| `email` | für den späteren Mailversand | nein |
| `steuerfall` | `"inland"` oder `"ausland_nicht_steuerbar"` | ja |

**Steuerfall `ausland_nicht_steuerbar`:** für Kunden im Nicht-EU-Ausland (z. B. Schweiz), deren Leistungen in
Deutschland nicht steuerbar sind. Dann müssen alle Positionen in der Excel **0 %** haben, und die Rechnung erhält
den Hinweistext aus `hinweis_nicht_steuerbar`. Welcher Fall zutrifft, klären Sie bitte im Zweifel mit Ihrer
Steuerberatung, das Programm prüft nur die Einheitlichkeit.

> Die Anschrift auf der PDF kommt aus `kunden.json`, **nicht** aus der Excel. Bitte prüfen Sie, dass beide
> übereinstimmen. Später warnt das Programm bei Abweichungen.

---

## 3. Eigene Excel-Rechnung verwenden

Ihre gewohnte Vorlage funktioniert. Eine leere Vorlage liegt außerdem unter `beispieldaten\rechnung_vorlage.xlsx`.
Wichtig sind:

- **Rechnungsnummer, Rechnungsdatum, Leistungsdatum** müssen ausgefüllt sein, jeweils in der Zelle **rechts neben**
  dem Stichwort. Das Leistungsdatum ist ein einzelner Tag, kein Zeitraum.
- **Positionen:** unter der Zeile „Artikelbezeichnung | Menge | Einheit | Preis/Einheit | … | USt. %“. Die Tabelle
  endet an der Zeile „Zwischensumme“ (oder „Summe“ / „Rechnungssumme“). Leere Zeilen dazwischen sind in Ordnung.
- **Rabatte:** als eigene Position, entweder mit negativer Menge (`-1`) oder negativem Preis (`-50`).
- **Einheiten:** Stk., Std., Tag, kg, m, psch. Andere Einheiten bitte melden, sie werden ergänzt.
- Die Datei muss **gespeichert** sein. Ist sie in Excel geöffnet, schließen Sie sie vorher.

Dann:

```powershell
uv run zugferd-erzeugen "C:\Pfad\zu\Rechnung 2026-042.xlsx" K-1001 "C:\Pfad\zu\RE-2026-042.pdf" --stammdaten meine_stammdaten
```

Pfade mit Leerzeichen bitte in Anführungszeichen setzen. **Achtung:** Eine vorhandene PDF mit demselben Namen
wird überschrieben (Archiv mit Schreibschutz kommt in der nächsten Version).

---

## 4. Fehlermeldungen

Das Programm erzeugt keine Datei, wenn etwas nicht stimmt, und sagt, was zu tun ist. Beispiele:

| Meldung | Was tun |
|---|---|
| `Rechnungsnummer fehlt (Zelle rechts neben „Rechnungsnummer:“ ist leer).` | Wert in der Excel eintragen |
| `Zeile 18: Menge fehlt.` | In Zeile 18 der Excel die Menge ergänzen oder die Zeile ganz leeren |
| `Einheit „Pkt.“ ist unbekannt …` | Einheit ändern oder an Felix melden |
| `„Rechnung.xlsx“ ist gerade geöffnet …` | Datei in Excel schließen |
| `Ende der Positionstabelle nicht gefunden …` | Unter den Positionen fehlt die Zeile „Zwischensumme“ |
| `… 0 % …` | Steuersatz passt nicht zum Steuerfall des Kunden |
| `Bitte Stammdaten prüfen: – IBAN ist ungültig. …` | Angaben in `firmen.json` / `kunden.json` korrigieren |
| `Kunde K-999 nicht gefunden.` | Kundennummer in `kunden.json` prüfen |

Erscheint stattdessen ein langer englischer Text („Traceback …“), ist das ein Programmfehler. Bitte die letzten
Zeilen kopieren und melden.

---

## 5. Woran Sie eine gültige E-Rechnung erkennen

- **Im Adobe Reader:** Links in der Leiste auf die Büroklammer (Anlagen) klicken. Dort liegt `factur-x.xml`.
- Jede Testrechnung, die wir erzeugen, wird zusätzlich mit dem offiziellen Prüfprogramm (Mustang) kontrolliert.
- Bitte laden Sie **echte** Rechnungen nicht bei Online-Prüfportalen hoch, die Daten verlassen sonst Ihren Rechner.

---

## 6. Was wir von Ihnen wissen möchten

Bitte prüfen Sie einige echte Rechnungen und notieren Sie:

- [ ] Stimmen alle Beträge (Positionen, Netto, Steuer, Brutto) mit Ihrer Excel überein?
- [ ] Stimmen Anschrift, Rechnungsnummer, Daten, Bankverbindung?
- [ ] Gefällt das Rechnungsbild? Fehlt etwas, das auf Ihren bisherigen Rechnungen steht?
- [ ] Gab es Excel-Dateien, die nicht funktioniert haben? (Fehlermeldung kopieren)
- [ ] Waren Fehlermeldungen verständlich?
- [ ] Bei Auslandskunden: Passt der Hinweistext?

Für Rückmeldungen genügen die Fehlermeldung und ein Screenshot. Echte Kundendaten müssen Sie nicht mitschicken.

---

## Bekannte Einschränkungen dieser Testversion

- Keine Oberfläche, keine Archivierung, kein Druck aus dem Programm (PDF normal ausdrucken geht natürlich).
- Es wird immer die erste Firma aus `firmen.json` verwendet.
- Das Land erscheint als Code („CH“) statt „Schweiz“.
- Gutschriften und Rechnungen an EU-Unternehmen (Reverse Charge) werden nicht unterstützt.
