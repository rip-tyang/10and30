# 10and30.xyz

A personal, 100% static 30×30 visual life archive (900 months). Each month distills up to 10 private notes from an external private notes repository into Abstract, Illustrative, and Chronicle artwork—while raw notes, intermediate briefs, and image metadata never enter this repository or the deployed site.

For coding-agent onboarding, start with [AGENTS.md](AGENTS.md).

## Privacy Guarantees

- **External notes only:** `NOTES_SOURCE_DIR` lives outside this repository (configured in gitignored `.env`). No raw notes are copied or submoduled here.
- **Gitignored private cache:** `.cache/` (`briefs/*.json`, `build_cache.json`, candidate images) and `review.html` are strictly local and gitignored.
- **Metadata-free exports:** `pipeline/pack.py` strips all EXIF, XMP, ICC, and PNG text chunks and runs an automated binary RIFF/WebP + raw-note leak audit on every build.
- **Pure static frontend:** Plain HTML, CSS, and vanilla JS in `site/` compiled into `dist/`—zero backend, zero auth, zero runtime API calls.

## Local Workflow

### 1. Setup

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
cp .env.example .env
# Edit .env to set NOTES_SOURCE_DIR and GEMINI_API_KEY
```

### 2. Verify Extraction (Zero Raw Text Printed)

```bash
.venv/bin/python pipeline/extract.py --dry-run
```

### 3. Compile Months

```bash
# Single month test (all 6 styles)
.venv/bin/python pipeline/compile.py --month 2026-10

# Filter by track or style
.venv/bin/python pipeline/compile.py --track abstract
.venv/bin/python pipeline/compile.py --style risograph

# Full incremental compile across all discovered months
.venv/bin/python pipeline/compile.py

# Procedural image preview (distillation still needs a current brief or Gemini)
.venv/bin/python pipeline/compile.py --month 2026-10 --mock
```

### 4. Review & Pick Candidates

Open the local gitignored `review.html` in your browser, click your preferred candidates, and run the generated `--pick` command:

```bash
.venv/bin/python pipeline/generate.py --pick 2026-10:risograph=2
```

### 5. Pack & Run Privacy Audit

```bash
.venv/bin/python pipeline/pack.py
# Or audit existing dist/ without repacking:
.venv/bin/python pipeline/pack.py --audit-only
```

### 6. Local Preview

```bash
.venv/bin/python -m http.server 8765 --bind 127.0.0.1 --directory dist
# Open http://127.0.0.1:8765/
```

### 7. Daily Automatic Monthly Updates (macOS `launchd`)

Runs locally at `09:00` every day (or on wake if asleep), checks the **previous calendar month**, skips with zero API calls if already live-compiled or if notes aren't written yet, and sends a macOS Notification Center alert on completion or any LLM/billing/push failure:

```bash
# Dry-run check & test macOS notification
.venv/bin/python pipeline/auto_update.py --dry-run
.venv/bin/python pipeline/auto_update.py --test-notify

# Install daily launchd job (uninstall / status / run-now also supported)
bash pipeline/install_schedule.sh install
```

## Deploying to GitHub Pages (`10and30.xyz`)

The [Pages workflow](.github/workflows/deploy-pages.yml) runs `make check` on
push to `main`, then publishes the checked-in `dist/` bundle. Artwork
compilation and curation run locally before the bundle is committed.

1. In GitHub → **Settings → Pages**:
   - Set **Source** to **GitHub Actions**.
   - Set **Custom domain** to `10and30.xyz` (backed by `dist/CNAME`) and enable **Enforce HTTPS** once DNS propagates.
2. In your DNS provider for `10and30.xyz`:
   - Add `A` records for `@` pointing to GitHub Pages IPs:
     - `185.199.108.153`
     - `185.199.109.153`
     - `185.199.110.153`
     - `185.199.111.153`
   - Optionally add a `CNAME` record for `www` pointing to `rip-tyang.github.io`.
