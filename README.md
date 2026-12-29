# prettymaps-xmas — Personalized Map Christmas Cards

Generate print-ready, personalized Christmas cards centered on any recipient's home address using OpenStreetMap data and [`prettymaps`](https://github.com/marceloprates/prettymaps).

![Example folded Christmas card for Wilhelm Tell, Bundesplatz 2, 3000 Bern](examples/Wilhelm_Tell/vorschau.png)

*Example output generated for **Wilhelm Tell, Bundesplatz 2, 3000 Bern** (`examples/Wilhelm_Tell/`).*

## Features

- **Folded greeting card (`weihnachtskarte.py`)**: Landscape folded greeting card (`200 × 100 mm` closed, `200 × 200 mm` opened flat, `300 DPI`, sRGB).
  - **Front**: Illustrated teal winter night sky, personalized island map with golden home star, coordinates, snowy village foreground, and recipient greeting.
  - **Inside**: Cartographic border with real DMS coordinates, sleigh route, compass rose, snowy Alps, signpost with distance to the North Pole, and open space for a handwritten message.
  - **Generic city mode (`--stadt`)**: Render a recipient-free card centered on a city (e.g. *"Herzliche Grüsse aus Bern"*).
- **Batch rendering (`batch_cards.py`)**: Render individualized folded cards or A6 postcards for an entire CSV list in parallel and build a contact sheet (`uebersicht.jpg`).
- **A6 postcard variant (`xmas_card.py`)**: Portrait A6 (`105 × 148 mm` + `3 mm` bleed) bauble-map postcard with print-ready front & back PDF/PNG.
- **Extensible print-ordering layer (`ordering/`, `order_cards.py`)**: Dry-run-safe adapters showing where to connect print-on-demand APIs (**Prodigi**, **Gelato**) or validate/export order manifests for photo print labs (`print-lab`).

## Setup

Requires Python 3.10+ and internet access when rendering (to geocode addresses via Nominatim and fetch OpenStreetMap geometries via Overpass).

```bash
cd prettymaps-xmas

# Option A: using uv
uv venv .venv-pm --python 3.12
uv pip install --python .venv-pm/bin/python -r requirements.txt

# Option B: using standard venv + pip
python3 -m venv .venv-pm
.venv-pm/bin/pip install -r requirements.txt
```

## Usage

### 1. Single folded card (20 × 10 cm landscape)

```bash
.venv-pm/bin/python weihnachtskarte.py \
  --name "Wilhelm Tell" \
  --address "Bundesplatz 2, 3000 Bern, Schweiz" \
  --out out_card
```

Outputs in `out_card/`:
- `vorderseite.jpg` / `vorderseite.png` — `200 × 100 mm` (`2362 × 1181 px` at 300 DPI)
- `innenseite.jpg` / `innenseite.png` — `200 × 200 mm` (`2362 × 2362 px` at 300 DPI, fold at `y = 100 mm`)
- `vorschau.png` — side-by-side preview with dashed fold guide

### 2. Generic city card (no recipient name)

```bash
.venv-pm/bin/python weihnachtskarte.py --stadt Bern
```

### 3. Batch rendering from a CSV address list

Use [`batch_cards.py`](batch_cards.py) to generate personalized cards for an entire list of recipients stored in a CSV file (semicolon `;` or comma `,` separated, UTF-8).

#### CSV format

Required columns: `vorname`, `nachname`, `strasse`, `plz`, `ort`  
Optional per-row columns: `land` (defaults to `Schweiz`), `gruss` (custom greeting), `wunsch` (custom bottom line), `radius` (custom map radius in metres).

See [`empfaenger.example.csv`](empfaenger.example.csv) for a ready-to-run Swiss sample list:

```csv
vorname;nachname;strasse;plz;ort;land
Wilhelm;Tell;Bundesplatz 2;3000;Bern;Schweiz
Heidi;Meier;Bahnhofstrasse 1;8001;Zürich;Schweiz
Globi;Vogel;Kapellplatz 1;6004;Luzern;Schweiz
Schellen;Ursli;Marktplatz 9;4001;Basel;Schweiz
Papa;Moll;Rue du Rhône 1;1204;Genève;Schweiz
Pingu;Antarktis;Piazza della Riforma 1;6900;Lugano;Schweiz
```

#### Step-by-step batch workflow

```bash
# 1. Copy the sample file to your private (gitignored) list and edit it
cp empfaenger.example.csv empfaenger.csv

# 2. Validate headers, required fields, and output folder names (offline, fast)
.venv-pm/bin/python batch_cards.py empfaenger.csv --validate-only

# 3. Smoke-test a single recipient before rendering the full list
.venv-pm/bin/python batch_cards.py empfaenger.csv --only "Wilhelm Tell" --out karten

# 4. Render all recipients in parallel (creates karten/<Vorname>_<Nachname>/ + uebersicht.jpg)
.venv-pm/bin/python batch_cards.py empfaenger.csv --out karten --jobs 3

# 5. Optional: batch-render A6 portrait postcards instead of folded cards
.venv-pm/bin/python batch_cards.py empfaenger.csv --format a6 --out karten_a6 --jobs 3
```

**Tips for large lists:**
- **Resumable by default:** Existing recipient folders are skipped automatically; simply re-run the same command to retry any failed geocoding/Overpass requests, or pass `--force` to overwrite.
- **Respect OpenStreetMap rate limits:** Keep `--jobs` at `2`–`3` so Nominatim and Overpass don't throttle your requests.
- **Overview sheet:** After rendering, open `karten/uebersicht.jpg` to visually inspect all card fronts on a single contact sheet before ordering.
- **Privacy:** `empfaenger.csv` and `karten/` are listed in `.gitignore` so personal addresses and generated cards are not accidentally committed.

### 4. A6 portrait postcard (optional variant)

```bash
.venv-pm/bin/python xmas_card.py \
  --name "Wilhelm Tell" \
  --address "Bundesplatz 2, 3000 Bern, Schweiz" \
  --out out
```

## Ordering Cards via API (Expansion Guide)

This repository includes an extensible ordering package (`ordering/`) and a CLI (`order_cards.py`) that runs in **safe dry-run mode by default** so you can inspect payloads and validate print specs before placing real orders.

### Provider Landscape (Switzerland & Europe)

| Provider | Public Self-Serve REST API? | Fulfillment / Notes | Adapter in `ordering/` |
| --- | --- | --- | --- |
| **Prodigi** | **Yes** (`v5` REST API + `sandbox_` test keys) | Multi-panel greeting cards (`Outer` + `Inner` assets), ships to CH/EU | `ProdigiProvider` (drafts by default via `submit: false`) |
| **Gelato** | **Yes** (`v4` Orders REST API + `orderType: "draft"`) | Localized EU/CH print network; expects print-ready PDF URL | `GelatoProvider` (drafts by default) |
| **Consumer Photo Labs** (e.g. local Swiss/EU photo printers) | No (web / desktop / mobile editors; B2B partner APIs are contract-based) | Matches standard `200 × 100 mm` / `200 × 200 mm` @ 300 DPI folded-card specs | `PrintLabExportProvider` (`--provider print-lab`; validates px dimensions & writes manifest) |

*Other developer-friendly alternatives worth considering for direct-mail automation in Europe include **Stannp** (direct mail postcards/cards) and **Print.one** (automated personalized greeting cards).*

### Trying the Ordering CLI (Dry-Run)

```bash
# 1. Validate 300 DPI folded-card dimensions & inspect the export manifest
.venv-pm/bin/python order_cards.py empfaenger.example.csv \
  --cards-dir examples --skip-missing --provider print-lab

# 2. Preview the Prodigi v5 JSON order payload
.venv-pm/bin/python order_cards.py empfaenger.example.csv \
  --cards-dir examples --skip-missing --provider prodigi \
  --asset-base-url https://cdn.example.com/cards

# 3. Preview the Gelato v4 draft order payload
.venv-pm/bin/python order_cards.py empfaenger.example.csv \
  --cards-dir examples --skip-missing --provider gelato \
  --asset-base-url https://cdn.example.com/cards
```

Once you have batch-rendered your own list into `karten/`, drop `--skip-missing` and point `--cards-dir karten` at your full `empfaenger.csv`.

To submit live (or sandbox) API calls, set `PRODIGI_API_KEY` (e.g. `sandbox_...`) or `GELATO_API_KEY`, host the rendered artwork on a public or presigned HTTPS URL (passed via `--asset-base-url`), verify your product SKU/UID against the provider's catalog endpoint, and add `--live`.

### Where to Expand

1. **Add a new print or direct-mail service** (e.g. Stannp, Print.one, Cloudprinter, or a custom B2B lab endpoint):
   - Subclass `CardOrderProvider` in [`ordering/providers.py`](ordering/providers.py) (interface defined in [`ordering/base.py`](ordering/base.py)).
   - Implement `build_payload()` and `submit_order()`.
   - Register the class in the `PROVIDERS` dict in `ordering/providers.py` — `order_cards.py` will pick it up automatically.
2. **Add automatic artwork upload**:
   - Look for `# EXPAND HERE` in `ProdigiProvider.build_payload()` and `GelatoProvider.build_payload()` to upload local JPG/PDF files to S3, Cloudflare R2, or the provider's upload endpoint and inject presigned URLs automatically.
3. **Adapt print dimensions / bleed for your chosen printer**:
   - Adjust `W, H` in `weihnachtskarte.py` (or add a PDF export helper combining `vorderseite` + `innenseite` for Gelato's single-PDF workflow).

## Project Structure

```text
prettymaps-xmas/
├── weihnachtskarte.py         # Folded 20x10 cm Christmas card generator
├── batch_cards.py             # Parallel CSV batch renderer (folded & A6) + validation + overview sheet
├── xmas_card.py               # A6 postcard generator + shared typography/map helpers
├── order_cards.py             # CLI to validate specs or submit orders (dry-run by default)
├── ordering/
│   ├── __init__.py
│   ├── base.py                # Recipient, CardAssets, OrderResult, CardOrderProvider ABC
│   └── providers.py           # Prodigi, Gelato, and generic print-lab export adapters
├── empfaenger.example.csv     # Sample Swiss recipient list (6 fictional characters at Swiss landmarks)
├── examples/
│   └── Wilhelm_Tell/          # Example rendered card (front, inside, preview)
├── fonts/                     # Bundled SIL OFL fonts (Cinzel, Cormorant Garamond, Great Vibes)
├── requirements.txt
└── .gitignore
```

## Credits & Licensing

- Map data: **© OpenStreetMap contributors** (ODbL), rendered with [`prettymaps`](https://github.com/marceloprates/prettymaps) and [`OSMnx`](https://github.com/gboeing/osmnx).
- Fonts in `fonts/` (`Cinzel`, `Cormorant Garamond`, `Great Vibes`): Google Fonts, licensed under the **SIL Open Font License 1.1**.
