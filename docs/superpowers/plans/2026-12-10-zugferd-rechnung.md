# ZUGFeRD-Rechnung aus Excel – Bauplan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.
>
> **Für Felix:** Du baust selbst. Jede Aufgabe folgt dem Muster *Test schreiben → scheitern sehen → Code schreiben → Test grün → committen*.
> Die Tests und Signaturen sind vorgegeben, den Funktionsinhalt schreibst du.

**Goal:** Aus einer ausgefüllten Excel-Rechnung + gespeichertem Kunden + eigener Firma eine gültige ZUGFeRD-2.5.2-PDF (EN 16931) erzeugen, speichern, archivieren und drucken – mit Flet-Oberfläche.

**Architecture:** Eine Kette reiner Python-Module (`excel_import` → `berechnung` → `erzeugen` → `ablage`), die über Dataclasses aus `modell.py` miteinander reden und ohne Oberfläche testbar sind. Nur `ui/` kennt Flet und ruft `erzeuge(...)` auf. Stammdaten liegen als JSON im Benutzerordner.

**Tech Stack:** Python 3.13, uv, `factur-x==7.10` (XML + Einbetten), `fpdf2==2.9.0` (sichtbare PDF, PDF/A-3B), `openpyxl==3.1.5`, `flet==1.1.4`, `pytest` (nur Entwicklung), Mustang-CLI (Java, nur Entwicklung).

**Spec:** `docs/superpowers/specs/2026-12-10-zugferd-rechnung-design.md`

## Global Constraints

- Python **3.13** (`.python-version`, `requires-python = ">=3.13,<3.14"`).
- Versionen fest: `flet==1.1.4`, `factur-x==7.10`, `fpdf2==2.9.0`, `openpyxl==3.1.5`.
- Geld immer `decimal.Decimal`, nie `float`; Rundung `ROUND_HALF_UP` auf 2 Stellen.
- Nur `src/zugferd/ui/` importiert `flet`.
- Fehler, die die Nutzerin sehen soll, werden als `RechnungsFehler(meldung)` geworfen – Meldung auf Deutsch, mit Zeile/Feld.
- Profil EN 16931, Typcode `380`, Währung `EUR`, Zahlungsart `58`, BT-24 `urn:cen.eu:en16931:2017`.
- Steuerkategorien nur `S` (Inland) und `O` (Kunde `ausland_nicht_steuerbar`).
- Archiv: nie überschreiben, Datei schreibgeschützt, Zeile in `archiv.csv`.
- „Gültig“ heißt: Mustang-Validator ohne Fehler.
- Stammdaten-Ordner: `%APPDATA%\ZUGFeRD\` (Windows), sonst `~/.zugferd/`.

## Review Focus

1. **Formeln in Zahlenzellen** (z. B. Menge `=2*3`): Erwartet wird der berechnete Wert, nicht der Text `"=2*3"`. → Test in Task 2 (`lade mit data_only=True`; Datei ohne gespeicherten Wert → verständlicher Fehler).
2. **Leerzeile mitten in den Positionen** bzw. **fehlendes Tabellenende**: Die Nutzerin erwartet keinen stillen Verlust von Zeilen und kein Weiterlesen in den Summenblock. → Tests in Task 2: Leerzeile wird übersprungen; halb gefüllte Zeile und fehlendes Endwort → Fehler.
3. **Zahlen als Text mit deutschem Komma** (`"1.000,50"`, `"19 %"`): Diese Werte sollen genauso funktionieren wie echte Zahlen. → Test in Task 2.
4. **Rechnungsnummer oder Kundenname mit Zeichen, die im Dateinamen verboten sind** (`RE/2026/042`, `Müller & Söhne: GmbH`): Die Datei soll trotzdem gespeichert werden. → Test in Task 7 (`dateiname` ersetzt `\/:*?"<>|` durch `-`).
5. **Excel-Datei ist gerade in Excel geöffnet** (unter Windows gesperrt): Die Nutzerin soll einen verständlichen Hinweis bekommen, keinen Absturz. → Test in Task 2: `PermissionError` → `RechnungsFehler("Datei ist geöffnet …")`.

---

### Task 0: Projekt einrichten

**Files:**
- Modify: `.python-version`, `pyproject.toml`
- Create: `tests/hilfen.py`, `tests/test_hilfen.py`
- Delete: `tests/.gitkeep`

**Interfaces:**
- Produces: `fuelle_vorlage(ziel: Path, kopf: dict[str, object] | None = None, positionen: list[tuple] | None = None) -> Path`.
  Das kopiert `beispieldaten/rechnung_vorlage.xlsx` nach `ziel` und schreibt die Kopfwerte in die Zelle rechts neben dem jeweiligen Stichwort:

  | Schlüssel | Zelle |
  |---|---|
  | `nummer` | B12 |
  | `datum` | D12 |
  | `leistungsdatum` | F12 |
  | `projekt` | H12 |
  | `bestellung` | B13 |
  | `ust_id` | D13 |

  Ohne `kopf` werden Standardwerte gesetzt: `RE-2026-001`, Datum `2026-03-05`, Leistungsdatum `2026-03-05`.
  `positionen` ist eine Liste von `(bezeichnung, menge, einheit, preis, ust)` und ersetzt die Zeilen ab Zeile 16. Überzählige alte Zeilen bis Zeile 19 werden geleert.

- [ ] **Step 1:** `.python-version` → `3.13`; in `pyproject.toml` `requires-python = ">=3.13,<3.14"`.
- [ ] **Step 2:** Abhängigkeiten: `uv add flet==1.1.4 factur-x==7.10 fpdf2==2.9.0 openpyxl==3.1.5` und `uv add --dev pytest`.
- [ ] **Step 3: Test schreiben** `tests/test_hilfen.py`

```python
def test_fuelle_vorlage_schreibt_kopf_neben_stichwort(tmp_path):
    pfad = fuelle_vorlage(tmp_path / "r.xlsx", {"nummer": "RE-1"})
    ws = openpyxl.load_workbook(pfad).active
    assert ws["A12"].value == "Rechnungsnummer:"
    assert ws["B12"].value == "RE-1"
```

- [ ] **Step 4:** `uv run pytest tests/test_hilfen.py -v` → FAIL (`fuelle_vorlage` fehlt).
- [ ] **Step 5:** `fuelle_vorlage` in `tests/hilfen.py` schreiben.
- [ ] **Step 6:** `uv run pytest -v` → PASS.
- [ ] **Step 7:** Commit: `git commit -m "chore: Python 3.13, Abhängigkeiten, Test-Hilfe"`

---

### Task 1: Datenmodell

**Files:**
- Modify: `src/zugferd/modell.py`
- Test: `tests/test_modell.py`

**Interfaces – Produces** (alles `@dataclass`, in dieser Feldreihenfolge):

```python
class RechnungsFehler(Exception): ...

Adresse(strasse: str, plz: str, ort: str, land: str = "DE")            # land = ISO-Code
Firma(name: str, adresse: Adresse, iban: str, bankname: str = "", bic: str = "",
      ust_id: str | None = None, steuernummer: str | None = None,
      handelsregister: str | None = None, geschaeftsfuehrer: str | None = None,
      telefon: str = "", email: str = "", web: str = "",
      zahlungsbedingungen: str = "", zahlungsziel_tage: int = 14,
      hinweis_nicht_steuerbar: str = "Nicht im Inland steuerbare Leistung.")
Kunde(kundennummer: str, name: str, adresse: Adresse, ansprechpartner: str = "",
      ust_id: str | None = None, email: str = "", steuerfall: str = "inland")
      # steuerfall: "inland" | "ausland_nicht_steuerbar"
Position(bezeichnung: str, menge: Decimal, einheit: str, preis: Decimal, ust_satz: Decimal)
      # einheit = UN/ECE-Code, z. B. "H87"
Rechnung(nummer: str, rechnungsdatum: date, leistungsdatum: date, positionen: list[Position],
         bestellnummer: str | None = None, projekt: str | None = None,
         kunden_ust_id: str | None = None, adressblock: list[str] = field(default_factory=list))
SteuerZeile(kategorie: str, satz: Decimal | None, basis: Decimal, steuer: Decimal)
Summen(netto: Decimal, steuer: Decimal, brutto: Decimal, steuerzeilen: list[SteuerZeile])
```

- [ ] **Step 1: Test** `test_kunde_standard_ist_inland`: `Kunde("K1", "X AG", Adresse("Str 1", "12345", "Ort")).steuerfall == "inland"` und `.adresse.land == "DE"`.
- [ ] **Step 2:** Test laufen lassen → FAIL.
- [ ] **Step 3:** Dataclasses wie oben in `modell.py`. Keine Logik.
- [ ] **Step 4:** → PASS.
- [ ] **Step 5:** Commit `feat: Datenmodell`.

---

### Task 2: Excel einlesen

**Files:**
- Modify: `src/zugferd/excel_import.py`
- Create: `src/zugferd/daten/einheiten.json`
- Test: `tests/test_excel_import.py`

**Interfaces:**
- Consumes: `Rechnung`, `Position`, `RechnungsFehler` (Task 1), `fuelle_vorlage` (Task 0).
- Produces: `lese_rechnung(pfad: Path) -> Rechnung`

**Festgelegte Werte:**
- `einheiten.json` (Schlüssel normalisiert = klein, ohne Punkt/Leerzeichen):
  `{"stk": "H87", "stück": "H87", "std": "HUR", "h": "HUR", "stunde": "HUR", "tag": "DAY", "kg": "KGM", "m": "MTR", "psch": "LS", "pauschal": "LS"}`
- Stichwort-Aliase (normalisiert):
  - `nummer`: `rechnungsnummer`, `rechnungsnr`, `re-nr`
  - `rechnungsdatum`: `rechnungsdatum`
  - `leistungsdatum`: `leistungsdatum`, `lieferdatum`
  - `bestellnummer`: `bestellung`, `bestellnummer`
  - `projekt`: `projekt`
  - `kunden_ust_id`: `ust. id`, `ust-id`, `ust-id kunde`
- Normalisierung: `str(wert).strip().rstrip(":").strip().lower()`.
- Positionsspalten nach Überschrift:
  - `artikelbezeichnung` → bezeichnung
  - `menge`
  - `einheit`
  - `preis/einheit` → preis
  - `ust. %` → ust_satz
- Ende der Positionen: erste Zelle beginnt mit einem Endwort `("zwischensumme", "rechnungssumme", "rechnungsumme", "summe", "gesamt")`. Komplett leere Zeilen werden übersprungen; kein Endwort bis Blattende → Fehler.
- Spalten-Aliase: `SPALTEN = {"bezeichnung": ["artikelbezeichnung", "bezeichnung", "beschreibung", "leistung"], "menge": ["menge", "anzahl"], "einheit": ["einheit", "me"], "preis": ["preis/einheit", "einzelpreis", "preis"], "ust_satz": ["ust. %", "ust %", "mwst. %", "mwst %", "ust"]}`; Kopfzeile nur, wenn dieselbe Zeile auch einen Menge-Alias enthält.
- Adressblock: Werte aus A4:A8 (nicht leer) → `adressblock`.
- Arbeitsmappe mit `openpyxl.load_workbook(pfad, data_only=True)` öffnen.

- [ ] **Step 1: Tests schreiben**

```python
def test_liest_kopf_und_positionen_der_vorlage(tmp_path):
    r = lese_rechnung(fuelle_vorlage(tmp_path / "r.xlsx"))
    assert r.nummer == "RE-2026-001"
    assert r.rechnungsdatum == date(2026, 3, 5) and r.leistungsdatum == date(2026, 3, 5)
    assert [p.bezeichnung for p in r.positionen] == [f"Testprodukt {i}" for i in (1, 2, 3, 4)]
    assert r.positionen[0] == Position("Testprodukt 1", Decimal("3"), "H87", Decimal("1000"), Decimal("19"))
    assert r.adressblock[0] == "Muster Kunde AG"

def test_datum_als_text(tmp_path):            # "05.03.2026" als Text → date(2026, 3, 5)
def test_zahlen_als_text_mit_komma(tmp_path): # Menge "1.000,50", USt "19 %" → Decimal("1000.50"), Decimal("19")
def test_fehlende_rechnungsnummer(tmp_path):  # B12 leer → RechnungsFehler, Meldung enthält "Rechnungsnummer"
def test_zeitraum_als_leistungsdatum(tmp_path):  # "01.10.–31.10.2026" → RechnungsFehler mit "Leistungsdatum"
def test_unbekannte_einheit(tmp_path):        # Einheit "Pkt." → RechnungsFehler mit "Pkt." und "einheiten.json"
def test_negativer_preis_wird_umgedreht(tmp_path):   # (Rabatt, 1, Stk., -50, 19) → menge -1, preis 50
def test_negative_menge_bleibt(tmp_path):            # (Rabatt, -3, Stk., 10, 19) → menge -3, preis 10
def test_menge_und_preis_negativ(tmp_path):          # (X, -1, Stk., -10, 19) → RechnungsFehler mit "Tippfehler"
def test_leerzeile_zwischen_positionen_wird_uebersprungen(tmp_path):  # A, leer, B → Positionen [A, B]
def test_halb_gefuellte_zeile_ist_fehler(tmp_path):                 # Bezeichnung ohne Menge → RechnungsFehler mit "Menge"
def test_fehlendes_tabellenende(tmp_path):                          # kein Endwort bis Blattende → "Ende der Positionstabelle"
def test_datei_gesperrt(tmp_path, monkeypatch):      # load_workbook wirft PermissionError → RechnungsFehler mit "geöffnet"
```


- [ ] **Step 2:** `uv run pytest tests/test_excel_import.py -v` → alle FAIL.
- [ ] **Step 3:** `lese_rechnung` umsetzen. Hilfsfunktionen nach Bedarf (`_normalisiere`, `_als_decimal`, `_als_datum`). Die Vorzeichenregel:

```python
if menge < 0 and preis < 0:
    raise RechnungsFehler(f"Zeile {nr}: Menge und Preis negativ – Tippfehler?")
if preis < 0:
    menge, preis = -menge, -preis
```

- [ ] **Step 4:** → alle PASS.
- [ ] **Step 5:** Commit `feat: Excel-Import mit Stichwörtern`.

---

### Task 3: Berechnung und Steuerfall

**Files:**
- Modify: `src/zugferd/berechnung.py`
- Test: `tests/test_berechnung.py`

**Interfaces:**
- Consumes: Task 1.
- Produces:
  - `zeilenbetrag(p: Position) -> Decimal`
  - `berechne(rechnung: Rechnung, kunde: Kunde) -> Summen`

**Festgelegte Werte:**
- `steuerzeilen` sortiert nach Satz aufsteigend.
- Bei `inland`: Kategorie `"S"` mit dem Satz.
- Bei `ausland_nicht_steuerbar`: genau eine Zeile `SteuerZeile("O", None, netto, Decimal("0.00"))`.

- [ ] **Step 1: Tests**

```python
def test_summen_wie_musterrechnung_e05():
    # E05: 20 × 9,90 @19 %, 50 × 5,50 @7 %
    s = berechne(rechnung([pos("20", "9.90", "19"), pos("50", "5.50", "7")]), inland)
    assert s.steuerzeilen == [SteuerZeile("S", Decimal("7"), Decimal("275.00"), Decimal("19.25")),
                              SteuerZeile("S", Decimal("19"), Decimal("198.00"), Decimal("37.62"))]
    assert (s.netto, s.steuer, s.brutto) == (Decimal("473.00"), Decimal("56.87"), Decimal("529.87"))

def test_summen_der_excel_vorlage():      # 3×1000, 4×1100, 2×60, 6×53 @19 → 7838.00 / 1489.22 / 9327.22
def test_rabattzeile_mindert_steuer():    # 20×9.90 @19 + (-1)×50 @19 → Basis 148.00, Steuer 28.12
def test_rundung_half_up():               # 1 × 0.125 → zeilenbetrag == Decimal("0.13")
def test_null_prozent_bei_inland_ist_fehler():      # RechnungsFehler mit "0 %"
def test_ausland_nur_null_prozent():                # Kunde ausland, Position 19 % → RechnungsFehler
def test_ausland_eine_steuerzeile_o():              # Kunde ausland, 2 Positionen 0 % → [SteuerZeile("O", None, netto, 0.00)], steuer 0
def test_negative_gesamtsumme_ist_fehler():         # nur Rabattzeile → RechnungsFehler mit "Gutschrift"
```

- [ ] **Step 2:** → FAIL.
- [ ] **Step 3:** Umsetzen. `quantize(Decimal("0.01"), ROUND_HALF_UP)` für Zeilenbetrag und Steuer pro Satz. Basis pro Satz = Summe der gerundeten Zeilenbeträge.
- [ ] **Step 4:** → PASS.
- [ ] **Step 5:** Commit `feat: Berechnung und Steuerfall`.

---

### Task 4: Stammdaten (JSON)

**Files:**
- Modify: `src/zugferd/stammdaten.py`
- Test: `tests/test_stammdaten.py`

**Interfaces:**
- Consumes: Task 1.
- Produces:
  - `datenordner() -> Path`: `%APPDATA%/ZUGFeRD` bzw. `~/.zugferd`, wird angelegt.
  - `lade_firmen(ordner: Path) -> list[Firma]` / `speichere_firmen(ordner: Path, firmen: list[Firma]) -> None`
  - `lade_kunden(ordner: Path) -> list[Kunde]` / `speichere_kunden(ordner: Path, kunden: list[Kunde]) -> None`
  - `lade_einstellungen(ordner: Path) -> dict` / `speichere_einstellungen(ordner: Path, werte: dict) -> None`.
    Schlüssel: `"gemerkte_firma"` (Firmenname), `"archivordner"` (Pfad als Text).
  - `finde_kunde(kunden: list[Kunde], name: str) -> Kunde | None`: Vergleich nach `strip().casefold()`.
  - `pruefe_firma(f: Firma, hat_auslandskunden: bool = False) -> list[str]`
  - `pruefe_kunde(k: Kunde) -> list[str]`

**Festgelegte Werte:**
- Dateien: `firmen.json`, `kunden.json`, `einstellungen.json`.
- Format: Liste von `dataclasses.asdict(...)`, UTF-8, `ensure_ascii=False`, `indent=2`.
- Fehlt eine Datei, ergibt das eine leere Liste bzw. ein leeres Dict.
- Prüfregeln (die Meldung nennt das Feld):
  - Name, Straße, PLZ, Ort, Land: Pflicht.
  - IBAN: Pflicht, `stdnum.iban.is_valid`.
  - USt-ID: falls gesetzt, `stdnum.eu.vat.is_valid`.
  - Firma: USt-ID oder Steuernummer, mindestens eins.
  - Firma bei `hat_auslandskunden`: Handelsregister ist Pflicht.

- [ ] **Step 1: Tests**

```python
def test_speichern_und_laden_rundreise(tmp_path):   # speichere_kunden → lade_kunden == ursprüngliche Liste
def test_fehlende_datei_ist_leere_liste(tmp_path):  # lade_firmen(tmp_path) == []
def test_umlaute_bleiben_lesbar(tmp_path):          # "Müller" steht wörtlich in kunden.json
def test_iban_pruefsumme():                         # "DE02120300000000202051" ok; "DE02120300000000202052" → Meldung mit "IBAN"
def test_firma_braucht_ustid_oder_steuernummer():
def test_handelsregister_pflicht_bei_auslandskunden():
def test_finde_kunde_ignoriert_gross_klein_und_leerzeichen():  # " muster kunde ag " findet "Muster Kunde AG"
```

- [ ] **Step 2:** → FAIL. **Step 3:** umsetzen. **Step 4:** → PASS.
- [ ] **Step 5:** Lege dir **von Hand** Testdaten in `datenordner()` an: eine Firma (Daten der Vorlage) und zwei Kunden (`Muster Kunde AG` inland, `Swiss Client AG` mit `steuerfall: "ausland_nicht_steuerbar"`, Land `CH`).
- [ ] **Step 6:** Commit `feat: Stammdaten als JSON`.

---

### Task 5: XML erzeugen

**Files:**
- Modify: `src/zugferd/erzeugen.py`
- Test: `tests/test_xml.py`

**Interfaces:**
- Consumes: Tasks 1, 3.
- Produces: `baue_xml(r: Rechnung, k: Kunde, f: Firma, s: Summen) -> bytes`. Das ruft `facturx.generate_xml(daten, flavor="factur-x", level="en16931", check_xsd=True)` auf.

**So baust du das Dictionary:**
Die Schlüssel sind BT-/BG-Nummern. Die Feldtabelle steht in `facturx/generate_xml.py` (Suche nach `"BG-4": {`). Werte sind Strings, Datumswerte sind `date`.

| Schlüssel | Wert |
|---|---|
| `BT-24` | `urn:cen.eu:en16931:2017` |
| `BT-1` | Rechnungsnummer |
| `BT-2` | Rechnungsdatum |
| `BT-3` | `380` |
| `BT-5` | `EUR` |
| `BT-72` | Leistungsdatum |
| `BT-13` / `BT-11` | Bestellnummer / Projekt, wenn vorhanden |
| `BT-9` | Datum + `zahlungsziel_tage` |
| `BT-20` | `zahlungsbedingungen` |
| `BT-81` | `58` |
| `BT-84` | IBAN |
| `BT-22` | Geschäftsführer und Handelsregister als Notiz mit Code `REG` (Format: Feldtabelle) |
| `BG-4` (Firma) | Party-Dict mit `name`, `addr_l1`, `postcode`, `city`, `country_code`, `vat_identifier`, `tax_identifier`, `legal_identifier` (= Handelsregister) |
| `BG-7` (Kunde) | `name`, `addr_l1`, `postcode`, `city`, `country_code`, `vat_identifier` (`r.kunden_ust_id` hat Vorrang vor `k.ust_id`). Die Kundennummer kommt in `identifiers` (siehe Feldtabelle) |
| `BG-25` (Positionen) | Liste: `BT-126` lfd. Nr., `BT-153`, `BT-129`, `BT-130`, `BT-146`, `BT-131`, `BT-151` Kategorie, `BT-152` Satz (**weglassen bei `O`**) |
| `BG-23` (Steuer) | aus `s.steuerzeilen`: `BT-116`, `BT-117`, `BT-118`, `BT-119` (**weglassen bei `O`**); bei `O` zusätzlich `BT-121` = `VATEX-EU-O`, `BT-120` = `f.hinweis_nicht_steuerbar` |
| Summen | `BT-106` = `BT-109` = netto, `BT-110` = steuer, `BT-112` = `BT-115` = brutto |

**Bei Kunde `ausland_nicht_steuerbar`:** `vat_identifier` weder bei `BG-4` noch bei `BG-7` setzen (BR-O-02).

- [ ] **Step 1: Tests** (XML mit `lxml.etree.fromstring` parsen, Namespaces über `facturx.get_xml_namespaces()`)

```python
def test_xml_inland_wie_e05():
    xml = baue_xml(*fall_e05())       # Hilfsfunktion im Test: Rechnung/Kunde/Firma wie E05, Summen per berechne()
    assert text(xml, "//rsm:ExchangedDocument/ram:ID") == "471102"
    assert text(xml, "//ram:ApplicableHeaderTradeSettlement/ram:SpecifiedTradeSettlementHeaderMonetarySummation/ram:GrandTotalAmount") == "529.87"
    assert texte(xml, "//ram:ApplicableHeaderTradeSettlement/ram:ApplicableTradeTax/ram:RateApplicablePercent") == ["7.00", "19.00"]
    assert text(xml, "//ram:SpecifiedTradeSettlementPaymentMeans/ram:TypeCode") == "58"

def test_xml_ausland_kategorie_o_ohne_ustid():
    # alle CategoryCode == "O"; keine RateApplicablePercent; ExemptionReasonCode == "VATEX-EU-O";
    # kein SpecifiedTaxRegistration/ID[@schemeID='VA']; SellerTradeParty/SpecifiedLegalOrganization/ID == Handelsregister
```

- [ ] **Step 2:** → FAIL.
- [ ] **Step 3:** `baue_xml` umsetzen. Bei Schemafehlern wirft factur-x eine Ausnahme. Fange sie ab und wirf sie als `RechnungsFehler("XML ungültig: …")` weiter.
- [ ] **Step 4:** → PASS. Vergleiche die erzeugte XML einmal mit `vorlagen/referenzen/E05_01_Einfach.xml` durch Ansehen. Die Struktur sollte gleich sein.
- [ ] **Step 5:** Commit `feat: EN-16931-XML mit factur-x`.

---

### Task 6: Sichtbare PDF, Einbetten, Kommandozeile → erste echte ZUGFeRD-Datei

**Files:**
- Modify: `src/zugferd/erzeugen.py`
- Create: `src/zugferd/daten/DejaVuSans.ttf`, `src/zugferd/daten/DejaVuSans-Bold.ttf` (freie Lizenz, von dejavu-fonts.github.io)
- Test: `tests/test_pdf.py`

**Interfaces:**
- Consumes: Tasks 2–5.
- Produces:
  - `baue_pdf(r: Rechnung, k: Kunde, f: Firma, s: Summen) -> bytes`: nur die sichtbare PDF.
  - `erzeuge(xlsx: Path, kunde: Kunde, firma: Firma) -> tuple[Rechnung, Summen, bytes]`: lesen → berechnen → XML → PDF → `facturx.generate_from_binary(pdf, xml, flavor="factur-x", level="en16931", check_xsd=True)`.
  - Kommandozeile: `uv run python -m zugferd.erzeugen <xlsx> <kundennummer> <ausgabe.pdf>`. Nimmt die erste Firma aus `lade_firmen(datenordner())`.

**Festgelegte Werte:**
- `FPDF(enforce_compliance="PDF/A-3B")`.
- sRGB-Output-Intent: Das Profil liegt in fpdf2 unter `fpdf/data/color_profiles/sRGB2014.icc`. Siehe `FPDF.add_output_intent` in der fpdf2-Doku zu PDF/A.
- Nur die eingebetteten DejaVu-Schriften verwenden, keine Standardschriften wie Helvetica (PDF/A verlangt eingebettete Schriften).
- Layout in dieser Reihenfolge:
  1. Absenderzeile
  2. Empfängerblock (aus `Kunde`)
  3. „Rechnung“
  4. Kopfdaten (Nr., Datum, Leistungsdatum, Projekt, Bestellung, USt-ID Kunde)
  5. „Alle Beträge in EUR“
  6. Tabelle Pos. | Artikelbezeichnung | Menge | Einheit | Preis/Einheit | Betrag | USt. % (mit `FPDF.table()`, Kopf wird auf Folgeseiten wiederholt)
  7. Netto
  8. pro Steuerzeile „zzgl. Umsatzsteuer X % von B“ bzw. bei `O` „Umsatzsteuer: 0,00 (nicht steuerbar)“ + Hinweistext
  9. Brutto
  10. Zahlungsinformationen (Bedingungen, fällig am, „Referenz: <Nummer>“)
  11. Bank-/Steuerinformationen
  12. Firmenfuß (Adresse, Kontakt, Handelsregister)
  13. Seitenzahl „Seite x / y“
- Zahlen deutsch formatiert: `1.234,56`.

- [ ] **Step 1: Tests**

```python
def test_erzeugte_pdf_enthaelt_factur_x_xml(tmp_path):
    _, s, pdf = erzeuge(fuelle_vorlage(tmp_path / "r.xlsx"), kunde_inland, firma)
    name, xml = facturx.get_xml_from_pdf(pdf, check_xsd=True)
    assert name == "factur-x.xml"
    assert b"9327.22" in xml

def test_sichtbare_pdf_zeigt_bruttobetrag(tmp_path):   # pypdf: Text der Seite 1 enthält "9.327,22"
def test_viele_positionen_mehrseitig(tmp_path):        # 60 Positionen → > 1 Seite, kein Fehler
```

(`pypdf` ist über factur-x schon installiert.)

- [ ] **Step 2:** → FAIL. **Step 3:** umsetzen. **Step 4:** → PASS.
- [ ] **Step 5: Mustang-Prüfung (Pflicht).**
  1. Java installieren: `brew install openjdk`. Unter Windows: Temurin JDK.
  2. Die aktuelle Mustang-CLI-JAR von mustangproject.org nach `werkzeuge/` laden. Nicht committen, in `.gitignore` aufnehmen.
  3. Zwei Rechnungen erzeugen: eine Inlandsrechnung aus der Vorlage plus Rabattzeile und eine an `Swiss Client AG`.
  4. Für jede: `java -jar werkzeuge/Mustang-CLI-*.jar --action validate --source rechnung.pdf`

  **Erwartet:** `status="valid"` im Bericht, für XML **und** PDF/A. Meldungen abarbeiten, bis beide gültig sind.
- [ ] **Step 6:** Beide PDFs in einem PDF-Programm öffnen und mit der Excel-Vorlage vergleichen. Sieht die Rechnung „richtig“ aus?
- [ ] **Step 7:** Commit `feat: ZUGFeRD-PDF erzeugen (Mustang-geprüft)`.

---

### Task 7: Speichern, Archivieren, Drucken

**Files:**
- Modify: `src/zugferd/ablage.py`
- Test: `tests/test_ablage.py`

**Interfaces:**
- Consumes: Task 1.
- Produces:
  - `dateiname(r: Rechnung, k: Kunde) -> str`: `"RE-<nummer>_<kundenname>.pdf"`. Leerzeichen werden zu `-`, die Zeichen `\/:*?"<>|` werden zu `-`. Ein Präfix `RE-` nur, wenn die Nummer nicht schon mit `RE` beginnt.
  - `speichere(pdf: bytes, ziel: Path) -> None`
  - `archiviere(pdf: bytes, r: Rechnung, k: Kunde, s: Summen, archivordner: Path) -> Path`
  - `drucke(pfad: Path) -> None`: Windows `os.startfile(pfad, "print")`, macOS/Linux `subprocess.run(["lp", str(pfad)])`.

**Festgelegte Werte:**
- Ablage unter `archivordner / str(r.rechnungsdatum.year) / dateiname(r, k)`.
- `archiv.csv` (Trennzeichen `;`, UTF-8 mit BOM, damit Excel Umlaute richtig zeigt). Spalten:
  `rechnungsnummer;rechnungsdatum;kunde;brutto;archiviert_am;sha256`
- Duplikatprüfung: Die Rechnungsnummer steht schon in `archiv.csv` → `RechnungsFehler("Rechnung <nr> ist bereits archiviert")`, nichts wird geschrieben.
- Nach dem Schreiben: `pfad.chmod(stat.S_IREAD)`.

- [ ] **Step 1: Tests**

```python
def test_dateiname_ohne_verbotene_zeichen():   # nummer "RE/2026/042", Kunde 'Müller & Söhne: GmbH' → "RE-2026-042_Müller-&-Söhne--GmbH.pdf"
def test_archivieren_legt_jahresordner_und_csv_an(tmp_path):
    p = archiviere(b"%PDF", r, k, s, tmp_path)
    assert p.parent.name == "2026" and p.read_bytes() == b"%PDF"
    zeile = (tmp_path / "archiv.csv").read_text("utf-8-sig").splitlines()[1].split(";")
    assert zeile[0] == r.nummer and zeile[5] == hashlib.sha256(b"%PDF").hexdigest()
def test_archivierte_datei_ist_schreibgeschuetzt(tmp_path):   # os.access(p, os.W_OK) is False
def test_doppelte_nummer_wird_abgelehnt(tmp_path):          # zweites archiviere → RechnungsFehler; Datei und CSV unverändert
```

- [ ] **Step 2:** → FAIL. **Step 3:** umsetzen. **Step 4:** → PASS.
- [ ] **Step 5:** Commit `feat: Speichern, Archiv, Drucken`.

---

### Task 8: Hauptfenster (Flet)

**Files:**
- Modify: `src/zugferd/__init__.py`, `src/zugferd/ui/hauptfenster.py`

**Interfaces:**
- Consumes:
  - `erzeuge` (Task 6)
  - `lade_*` / `speichere_einstellungen` / `finde_kunde` (Task 4)
  - `lese_rechnung` (Task 2, für den Kundenvorschlag)
  - `ablage` (Task 7)
- Produces:
  - `hauptfenster.main(page: ft.Page)`: async, wie in `spikes/demo_flet.py`.
  - `zugferd.main()`: ruft `ft.run(hauptfenster.main)` auf.

**Festgelegtes Verhalten** (Skizze in Spec 5.1):
- Kunde und Firma als `ft.Dropdown`. Die Firmenauswahl ist mit `einstellungen["gemerkte_firma"]` vorbelegt. Die Checkbox „merken“ speichert die Auswahl.
- Nach Wahl der Excel: `lese_rechnung` → `finde_kunde(kunden, r.adressblock[0])` → Treffer vorauswählen. Ohne Treffer: Hinweis „Kunde nicht gefunden – bitte anlegen“. Den ＋-Knopf verdrahtest du erst in Task 10.
- Bei jedem gewählten Kunden: `adress_abweichungen(r.adressblock, kunde)` (neu in `stammdaten.py`, mit Tests). Prüft, ob Name, Straße und „PLZ Ort“ der Stammdaten im Excel-Adressblock vorkommen (`strip().casefold()`, Reihenfolge egal). Meldungen erscheinen gelb unter dem Kunden-Dropdown; Erzeugen bleibt möglich. Die PDF und die XML nutzen immer die Stammdaten, die Excel dient nur der Kontrolle.
- „PDF erzeugen“ ist erst aktiv, wenn Excel, Kunde und Firma gewählt sind. Jeder `RechnungsFehler` wird als rote Statuszeile angezeigt, das Programm stürzt nicht ab.
- **Speichern unter:** `FilePicker.save_file(file_name=dateiname(...), allowed_extensions=["pdf"])` → `speichere`.
- **Archivieren:** Ist kein Archivordner gesetzt, kommt `FilePicker.get_directory_path()` und der Pfad wird in den Einstellungen gespeichert. Danach `archiviere`.
- **Drucken:** in eine temporäre Datei schreiben (`tempfile`) und dann `drucke` aufrufen.
- **Per Mail:** Der Knopf ist sichtbar, aber `disabled=True`, Tooltip „kommt später“.

- [ ] **Step 1:** `uv run zugferd` startet das Fenster. (Hier ohne automatischen Test, die Logik ist in Tasks 2–7 getestet.)
- [ ] **Step 2: Handprüfung**, jeder Punkt muss stimmen:
  1. Vorlage wählen → „Muster Kunde AG“ wird vorausgewählt.
  2. Erzeugen → grüne Meldung.
  3. Speichern unter → Datei liegt am gewählten Ort.
  4. Archivieren zweimal → beim zweiten Mal eine rote Meldung.
  5. Drucken öffnet den Druck.
  6. Excel mit 0 % für den Inlandskunden → rote Meldung.
  7. Firma „merken“, Neustart → die Firma ist vorausgewählt.
- [ ] **Step 3:** Commit `feat: Hauptfenster`.

---

### Task 9: PLZ- und Länderdaten

**Files:**
- Create:
  - `werkzeuge/erzeuge_plz_csv.py`
  - `werkzeuge/erzeuge_laender_json.py`
  - `src/zugferd/daten/plz.csv`
  - `src/zugferd/daten/laender.json`
- Modify: `src/zugferd/plz.py`
- Test: `tests/test_plz.py`

**Interfaces:**
- Produces:
  - `orte_zur_plz(plz: str) -> list[tuple[str, str]]`: `[(ort, land), …]`, sortiert. Liest `plz.csv` beim ersten Aufruf (`functools.cache`).
  - `strassen_vorschlaege(plz: str, anfang: str) -> list[str]`: OpenPLZ, Timeout 3 s, bei jedem Fehler `[]`. Die Anfrage geht nur raus, wenn `len(anfang) >= 3`.
  - `laender() -> list[tuple[str, str]]`: `[(name_de, iso)]`, DE/AT/CH zuerst, dann alphabetisch.

**Festgelegte Werte:**
- **`erzeuge_plz_csv.py`:**
  - Lädt `https://download.geonames.org/export/zip/{DE,AT,CH,LI}.zip` mit `urllib`, liest die TSV-Datei darin (Spalten: Land, PLZ, Ort, …).
  - Schreibt `plz;ort;land`, ohne Duplikate, sortiert.
  - Erste Kommentarzeile: `# Quelle: GeoNames (geonames.org), Lizenz CC BY 4.0`. `orte_zur_plz` überspringt Zeilen mit `#`.
- **`erzeuge_laender_json.py`:**
  - Einmalig mit `uv run --with pycountry`, deutsche Namen über `gettext.translation("iso3166-1", pycountry.LOCALES_DIR, languages=["de"])`.
  - `pycountry` ist **keine** Abhängigkeit des Programms.
- **OpenPLZ:** Den Endpunkt für Straßen in der API-Doku auf openplzapi.org nachsehen (Straßen nach PLZ + Namensanfang, DE/AT/CH haben eigene Pfade). Für die Anfrage `urllib.request` nutzen, keine neue Abhängigkeit.

- [ ] **Step 1: Tests**

```python
def test_plz_berlin():            assert ("Berlin", "DE") in orte_zur_plz("10115")
def test_plz_mehrdeutig():        assert {("Wien", "AT")} <= set(orte_zur_plz("1010")) and any(l == "CH" for _, l in orte_zur_plz("1010"))
def test_plz_unbekannt():         assert orte_zur_plz("00000") == []
def test_strassen_offline(monkeypatch):   # urlopen wirft URLError → []
def test_laender_reihenfolge():   assert [i for _, i in laender()[:3]] == ["DE", "AT", "CH"]
```

- [ ] **Step 2:** Die beiden Werkzeug-Skripte ausführen → die Dateien in `daten/` entstehen. Stichprobe in Excel öffnen.
- [ ] **Step 3:** → Tests FAIL. **Step 4:** `plz.py` umsetzen. **Step 5:** → PASS.
- [ ] **Step 6:** Commit `feat: PLZ- und Länderdaten`. Die Werkzeug-Skripte und die erzeugten Dateien kommen mit in den Commit.

---

### Task 10: Stammdaten-Maske

**Files:**
- Modify: `src/zugferd/ui/stammdaten_dialog.py`, `src/zugferd/ui/hauptfenster.py` (＋/✎-Knöpfe verdrahten)

**Interfaces:**
- Consumes:
  - `pruefe_firma`, `pruefe_kunde`, `speichere_*` (Task 4)
  - `orte_zur_plz`, `strassen_vorschlaege`, `laender` (Task 9)
- Produces: `async oeffne_dialog(page: ft.Page, eintrag: Firma | Kunde | None, art: str, vorbelegung: list[str] | None = None) -> Firma | Kunde | None`.
  `art` ist `"firma"` oder `"kunde"`. `vorbelegung` ist der Adressblock aus der Excel. Die Funktion gibt den gespeicherten Eintrag zurück, bei Abbruch `None`.

**Festgelegtes Verhalten:**
- Ein `ft.AlertDialog`, die Felder hängen von `art` ab (Spec 5.4). Land ist ein Dropdown aus `laender()`, vorbelegt mit DE. Steuerfall (nur beim Kunden) ist ein Dropdown „Inland“ / „Ausland, nicht steuerbar“.
- PLZ-Feld `on_change`:
  - Ist `orte_zur_plz` eindeutig, werden Ort und Land gesetzt.
  - Bei mehreren Treffern erscheint eine Auswahl („1010 Wien (Österreich)“ / „1010 Lausanne (Schweiz)“), ein Klick setzt beides.
  - Ohne Treffer passiert nichts.
- Straßenfeld: Ab 3 Zeichen kommen Vorschläge aus `strassen_vorschlaege`, mit 400 ms Verzögerung nach dem letzten Tastendruck (`asyncio.sleep`, die vorige Abfrage wird abgebrochen). Ohne Netz bleibt es ein normales Textfeld.
- Vorbelegung aus der Excel (`adressblock`):
  - Zeile 1 → Name
  - Zeile 2 → Ansprechpartner
  - Zeile 3 → Straße
  - Zeile 4 → PLZ + Ort, getrennt am ersten Leerzeichen
  - Zeile 5 → Land, abgeglichen über `laender()`
- Speichern: `pruefe_*` liefert Meldungen → sie stehen rot unter den Feldern, der Dialog bleibt offen. Liefert es keine Meldung, wird gespeichert, der Dialog schließt sich und das Dropdown im Hauptfenster wird aktualisiert.

- [ ] **Step 1: Handprüfung**, jeder Punkt muss stimmen:
  1. Neuer Kunde aus „Kunde nicht gefunden“ → Formular ist vorausgefüllt.
  2. PLZ `10115` → Berlin.
  3. PLZ `1010` → Auswahl Wien/Lausanne.
  4. Falsche IBAN → rote Meldung, Speichern wird verhindert.
  5. Ohne WLAN → Straßenfeld funktioniert normal.
  6. Kunde bearbeiten → Änderung steht in `kunden.json`.
- [ ] **Step 2:** Commit `feat: Stammdaten-Maske`.

---

### Task 11: Windows-Programm bauen

**Files:**
- Create: `README.md` (Inhalt: Bauen, Starten, Stammdaten-Ordner, Mustang-Prüfung)

- [ ] **Step 1:** Auf einem Windows-Rechner bzw. in einer VM das Repo klonen und `uv sync` ausführen.
- [ ] **Step 2:** Bauen mit `uv run flet build windows`. Laut Flet-Doku braucht das Flutter SDK und Visual Studio mit C++. Klappt das nicht, als Ersatz `uv run flet pack src/zugferd/__init__.py`. Prüfen, dass `daten/` mitkopiert wird.
- [ ] **Step 3: Handprüfung auf Windows:**
  1. Programm starten.
  2. Stammdaten liegen in `%APPDATA%\ZUGFeRD\`.
  3. Rechnung erzeugen → Mustang `valid`.
  4. Drucken über das Standard-PDF-Programm funktioniert.
- [ ] **Step 4:** Commit `docs: README und Windows-Build`.

---

**Später (nicht in diesem Plan):** Mailversand (SMTP / Outlook), Stammdaten-Austausch, weitere Steuerfälle, Gutschriften.
