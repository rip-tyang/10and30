# 10and30.xyz — Project Plan & Architecture Handover

## 1. Project Overview

**10and30.xyz** is a personal, static web archive that visualizes a 900-month human lifespan (75 years) as a **30×30 square grid**. Each square corresponds to one month of life.

For each month, a private set of **up to 10 personal notes** (stored in a separate, pre-existing private notes repository) is distilled into a private monthly brief and compiled into **two complementary visual tracks**:

* **Abstract / Mood styles:** Subtle, non-representational artwork capturing the emotional tone, temperature, and feeling of the month.
* **Illustrative / Narrative styles:** Symbolic, text-free visual scenes that weave the month's key moments into one cohesive illustration without exposing real names, faces, or literal private text.

The public website displays the compiled artworks in an interactive 30×30 mosaic where visitors (and the owner) can toggle across all 6 initial styles—both globally across the entire life grid and individually inside a zoomed-in month view—while the raw text notes remain strictly private and never enter the public site or repository.

## 2. Core Principles & Explicit Non-Goals

### Design Principles

* **Privacy by design:** Raw notes, personal names, and intermediate briefs never leave the local machine or private notes repository. Abstract tiles reveal only emotional resonance; narrative tiles use anonymized, symbolic scenes with zero readable text or identifiable faces.
* **Zero backend, zero maintenance:** The public site is 100% static HTML, CSS, JavaScript, WebP images, and a single `manifest.json`. Hosting costs \$0/month and should remain runnable a decade from now with minimal dependency rot.
* **Multi-style extensibility:** Artworks are pre-compiled per `(month, style)`. Adding a new abstract or narrative style in the future should only require adding one style template and running an incremental compile pass—never regenerating existing styles.
* **10 as a ceiling, not a floor:** A month can contain anywhere from 1 to 10 notes. The pipeline works cleanly regardless of note count.
* **Graceful past & future handling:** Past years without detailed notes can be bulk-painted as **Eras** (e.g., Childhood, College) using soft color washes; living past 900 months unlocks optional **Bonus Rows** below the 30×30 grid.

### Explicit Non-Goals (Do Not Build)

* No backend server, database, serverless functions, or runtime AI API calls.
* No user accounts, authentication, multi-user onboarding, or billing.
* No social features (feeds, likes, comments, public discovery).
* No client-side encryption of raw notes inside the public bundle (raw text is simply never shipped).
* No streaks, gamification, or native mobile apps.
* No identifiable personal details, real faces, proper nouns, or rendered text/letters inside any generated artwork.

## 3. Repository & Privacy Architecture

The system enforces a strict one-way boundary between the **existing private notes repository** and the **`10and30.xyz` repository**.

| Zone | Location | Contains | Visibility |
| :--- | :--- | :--- | :--- |
| **Source Notes** | Separate existing notes repo (external path) | Raw monthly Markdown notes (only a subset feeds `10and30`) | Strictly private (read-only input) |
| **Local Private Cache** | `.cache/` (gitignored inside `10and30` or stored in notes repo) | `briefs/*.json`, `build_cache.json` (SHA-256 hashes), candidate review images | Strictly private (never committed to public repo) |
| **10and30 Repo** | New `10and30` repository | `pipeline/` compiler scripts, `styles/` templates, `site/` static frontend, `dist/` compiled public output | Public or private (contains zero raw notes) |
| **Public Deployment** | Cloudflare Pages / GitHub Pages (`10and30.xyz`) | `dist/` only: `index.html`, CSS/JS, `manifest.json`, metadata-stripped `.webp` tiles & sprite sheets | Public static CDN |

### Key Integration Rules

1. **No Git submodules or copied notes:** Pass the external notes repository path at compile time via `.env` or CLI flag (e.g., `python compile.py --source /path/to/notes-repo`).
2. **Narrow extraction contract:** Configure the parser to read *only* the designated subset of the notes repo—either a dedicated subfolder (e.g., `monthly/YYYY-MM.md`), a frontmatter flag (`10and30: true`), or a specific Markdown heading block (e.g., `## 10and30` or `## Top 10`) inside existing monthly notes.
3. **One-way automation (optional future step):** Local CLI compilation is the default. If automated CI is ever added later, trigger it from the *private notes repo* to push only compiled `.webp` + `manifest.json` files to `10and30`—never grant the public repo read access to the private notes repo.

### Proposed Repository Layout (`10and30`)

```text
10and30/
├── PLAN.md
├── .env.example                 # NOTES_SOURCE_DIR, LLM_API_KEY, IMAGE_API_KEY
├── .gitignore                   # Ignores .env, .cache/, review.html
├── config.yaml                  # Public-safe grid config (start month, eras, extraction rule)
├── styles/
│   ├── colorfield.yaml          # Abstract 1: Atmospheric Color-Field Wash
│   ├── ink_wash.yaml            # Abstract 2: Sumi Ink & Mineral Wash
│   ├── geometric_light.yaml     # Abstract 3: Minimalist Geometric Light Study
│   ├── risograph.yaml           # Narrative 1: Risograph Print (with 4% margin trim)
│   ├── woodblock.yaml           # Narrative 2: Japanese Shin-Hanga Woodblock
│   └── stained_glass.yaml       # Narrative 3: Stained Glass Mosaic
├── pipeline/
│   ├── extract.py               # Read-only parser for external notes repo
│   ├── distill.py               # Stage 1: Raw notes -> private briefs/YYYY-MM.json (mood + scene)
│   ├── generate.py              # Stage 2-3: Brief + style template -> candidate images
│   ├── pack.py                  # Stage 4: Strip EXIF, crop, WebP, sprite sheets, manifest.json
│   └── compile.py               # CLI orchestrator with SHA-256 incremental caching
├── site/
│   ├── index.html
│   ├── styles.css
│   └── app.js                   # Vanilla JS 30x30 grid, sprite renderer, grouped style switcher, lightbox
└── dist/                        # Compiled static output deployed to 10and30.xyz
    ├── index.html
    ├── styles.css
    ├── app.js
    ├── manifest.json
    ├── sprites/
    │   ├── colorfield.webp      # Single sprite sheet of 128x128 thumbnails per style
    │   ├── ink_wash.webp
    │   ├── geometric_light.webp
    │   ├── risograph.webp
    │   ├── woodblock.webp
    │   └── stained_glass.webp
    └── tiles/
        ├── colorfield/YYYY-MM.webp
        ├── ink_wash/YYYY-MM.webp
        ├── geometric_light/YYYY-MM.webp
        ├── risograph/YYYY-MM.webp
        ├── woodblock/YYYY-MM.webp
        └── stained_glass/YYYY-MM.webp
```

## 4. The 4-Stage Artwork Compilation Pipeline

### Stage 1: Private Dual-Track Distillation (`extract.py` + `distill.py`)

Raw notes are **never** sent directly to an image generator. Instead, a single private LLM call distills the month's extracted notes into one unified, style-agnostic `brief.json` saved only in `.cache/briefs/YYYY-MM.json`. It produces both a **`mood` profile** (for Abstract styles) and a **symbolic `scene` profile** (for Narrative styles), anchored to the same emotional arc and palette so switching tracks for the same month feels cohesive.

**Target `brief.json` Schema:**

```json
{
  "month": "2026-12",
  "source_hash": "sha256:...",
  "shared": {
    "emotional_arc": "Sustained effort releasing into quiet relief and inner warmth",
    "mood_keywords": ["stillness", "relief", "quiet warmth", "clarity"],
    "palette": ["deep slate indigo", "cool winter mist", "muted amber glow", "raw linen"]
  },
  "mood": {
    "vectors": {
      "valence": 0.72,
      "energy": 0.35,
      "warmth": 0.58,
      "density": 0.30,
      "tension": 0.20
    },
    "movement": "slow horizontal drift with soft atmospheric diffusion",
    "texture_feel": "quiet, unhurried, matte grain with subtle luminosity"
  },
  "scene": {
    "hero_setting": "A warm wooden window sill overlooking snow-covered pines at dusk",
    "symbolic_motifs": [
      "a steaming ceramic bowl of ramen",
      "an open book resting on the sill",
      "a glowing geometric constellation in the twilight sky"
    ],
    "lighting": "warm interior glow contrasting with deep cool twilight outside",
    "composition_focus": "foreground objects framing a quiet expansive view"
  }
}
```

**Distillation Guardrails:**

* Strip all proper nouns, people's names, companies, addresses, and identifiable faces from both `mood` and `scene`.
* `mood` must contain **zero concrete objects** (purely emotional, chromatic, and textural).
* `scene` must unify the month into **one single setting with 2–3 woven symbolic motifs** (never a cluttered collage of 10 separate items and never any readable text).
* Because `brief.json` is cached privately, adding a new style in either track reuses the existing brief without re-running LLM distillation.
* The numeric `mood.vectors` (`0.0` to `1.0`) also enable future **\$0 procedural/generative code styles** (Canvas/SVG shaders) alongside AI-rendered styles.

### Stage 2: Style-Locked Prompt Composition (`styles/*.yaml` + `generate.py`)

Each art style is a versioned YAML template declaring `track: abstract` or `track: narrative`, optional post-processing flags (such as `crop_margin: 0.04`), and medium/composition rules. Every template enforces:

* **Full-bleed 1:1 square composition** (edge-to-edge, no frames or text/letters).
* **Track-specific guardrails:** `abstract` styles explicitly ban recognizable objects, landscapes, horizons, and figures; `narrative` styles enforce bold silhouettes and a single unified scene rather than split panels.
* **Thumbnail legibility:** Clear color contrast and restrained detail so every tile reads cleanly at ~24–32px in the 30×30 grid and holds up at 1024×1024 in the lightbox.

#### Initial 6 Art Styles (2 Tracks)

| Style ID | Track | Display Name | Visual Direction & Prompt Anchors |
| :--- | :--- | :--- | :--- |
| `colorfield` | Abstract | **Atmospheric Color-Field Wash** | Inspired by Rothko and Helen Frankenthaler. Soft, translucent layers of oil and watercolor pigment bleeding gently across fine raw canvas. Adjacent months flow into a meditative tapestry. |
| `ink_wash` | Abstract | **Sumi Ink & Mineral Wash** | Minimalist diluted indigo/charcoal ink clouds drifting across textured handmade washi paper, accented by subtle mineral pigment veils or faint gold-dust shimmer. |
| `geometric_light` | Abstract | **Minimalist Geometric Light Study** | Inspired by James Turrell and Josef Albers. Softly diffused nested translucent rectangles and quiet atmospheric light planes with fine matte grain. Crisp when tiled 30×30. |
| `risograph` | Narrative | **Risograph Print** | Limited 4-ink palette (e.g., deep indigo, vermilion, golden ochre, off-white) with subtle halftone grain and bold graphic silhouettes. Configure `crop_margin: 0.04` to trim print paper borders flush. |
| `woodblock` | Narrative | **Japanese Shin-Hanga Woodblock** | Crisp dark sumi ink outlines and soft bokashi atmospheric gradients. Serene, timeless archival illustration feel. |
| `stained_glass` | Narrative | **Stained Glass Mosaic** | Translucent jewel-toned glass panels separated by clean dark charcoal leading lines. Bold simplified shapes that unify the entire 30×30 grid into a mosaic when zoomed out. |

### Stage 3: Incremental Hash Caching & Local Curation

* Track a private `.cache/build_cache.json` keyed by `(month, style_id)` storing `source_hash`, `brief_hash`, `style_hash`, and `model_version`.
* Running `compile.py` skips any `(month, style_id)` whose hashes are unchanged. Editing one month's note invalidates only that month; adding a new style generates only the new style across existing briefs.
* Support selective compilation via CLI flags (e.g., `--track abstract`, `--style risograph`, or `--month 2026-12`) so you can test or expand styles incrementally.
* Generate **2 candidates** per new `(month, style_id)` into `.cache/candidates/` and generate a local, gitignored `review.html` contact sheet so the owner can quickly pick the preferred tile (or flag a regeneration) before promoting the winner to Stage 4.

### Stage 4: Privacy Stripping & Grid Post-Processing (`pack.py`)

For every promoted winner image:

1. **Strip all metadata:** Re-encode via `Pillow` (Python) or `sharp` (Node) without copying EXIF, XMP, or PNG `tEXt`/`iTXt` chunks—preventing any prompt or model metadata from leaking into public files.
2. **Per-style margin trim:** Apply the style's configured `crop_margin` (e.g., 3–4% center-crop for `risograph` to remove paper margins) so every tile sits flush edge-to-edge in the grid.
3. **Dual-resolution WebP export:**
   * Full-res lightbox tile: `1024×1024` `.webp` saved to `dist/tiles/{style_id}/{YYYY-MM}.webp`.
   * Grid thumbnail: `128×128` `.webp` packed into a single per-style sprite sheet (`dist/sprites/{style_id}.webp`) so the entire 900-month view loads in **one HTTP request per style**.
4. **Dominant color extraction:** Compute the dominant hex color of each tile (or month baseline) and write it into `dist/manifest.json` for instant placeholders and a built-in **Pure Color Mosaic** toggle.

## 5. Public Data Schema (`dist/manifest.json`)

Contains **zero raw notes, zero prompts, and zero private file paths**.

```json
{
  "version": 1,
  "generatedAt": "2026-12-21T00:00:00Z",
  "grid": {
    "columns": 30,
    "rows": 30,
    "startMonth": "YYYY-MM",
    "allowBonusRows": true
  },
  "defaultStyle": "colorfield",
  "styles": [
    {
      "id": "colorfield",
      "track": "abstract",
      "label": "Color-Field Wash",
      "description": "Translucent pigment veils on raw canvas",
      "sprite": "sprites/colorfield.webp",
      "tileSize": 128,
      "spriteCols": 30
    },
    {
      "id": "ink_wash",
      "track": "abstract",
      "label": "Sumi Ink Wash",
      "description": "Diluted ink and mineral wash on washi paper",
      "sprite": "sprites/ink_wash.webp",
      "tileSize": 128,
      "spriteCols": 30
    },
    {
      "id": "geometric_light",
      "track": "abstract",
      "label": "Geometric Light",
      "description": "Softly diffused nested light planes",
      "sprite": "sprites/geometric_light.webp",
      "tileSize": 128,
      "spriteCols": 30
    },
    {
      "id": "risograph",
      "track": "narrative",
      "label": "Risograph Print",
      "description": "Limited-ink halftone graphic print",
      "sprite": "sprites/risograph.webp",
      "tileSize": 128,
      "spriteCols": 30
    },
    {
      "id": "woodblock",
      "track": "narrative",
      "label": "Shin-Hanga Woodblock",
      "description": "Sumi ink outlines with soft atmospheric gradients",
      "sprite": "sprites/woodblock.webp",
      "tileSize": 128,
      "spriteCols": 30
    },
    {
      "id": "stained_glass",
      "track": "narrative",
      "label": "Stained Glass",
      "description": "Jewel-toned glass panels with dark leading",
      "sprite": "sprites/stained_glass.webp",
      "tileSize": 128,
      "spriteCols": 30
    }
  ],
  "eras": [
    {
      "label": "Early Years",
      "from": "YYYY-MM",
      "to": "YYYY-MM",
      "color": "#d8dce3"
    }
  ],
  "months": {
    "2026-12": {
      "index": 360,
      "spritePos": [0, 12],
      "color": "#4f6272",
      "styles": [
        "colorfield",
        "ink_wash",
        "geometric_light",
        "risograph",
        "woodblock",
        "stained_glass"
      ]
    }
  }
}
```

## 6. Static Frontend Specification (`site/`)

Build with **plain HTML, CSS, and vanilla JavaScript** (no heavy framework required) for maximum longevity and instant load times.

### Core UI Features

* **30×30 Life Grid:** Responsive square grid displaying all 900 months (plus bonus rows if `index >= 900`).
  * Compiled months render from the active style's sprite sheet (using CSS `background-position` or a `<canvas>` layer for crisp zoom/pan).
  * Uncompiled past months fall back to their configured **Era** color wash (or subtle muted neutral).
  * Future months render as quiet, faint empty cells.
* **Grouped Global Style Switcher:** Clean, minimal header bar grouping styles by track—**Abstract** (`Color-Field`, `Sumi Ink`, `Geometric Light`) and **Illustrative** (`Risograph`, `Woodblock`, `Stained Glass`)—plus a free **Pure Color** mode rendered directly from `manifest.json` hex values. Switching styles smoothly cross-fades the entire 30×30 mosaic.
* **Hover Tooltip:** Subtle readout showing `YYYY-MM`, age (`Age 32y 4m`), and optional public Era label.
* **Month Lightbox Modal:** Clicking any compiled month opens a centered full-resolution view (`1024×1024` `.webp`, lazy-loaded on demand) with:
  * Grouped per-month style toggle pills to flip seamlessly between Abstract and Illustrative interpretations of that exact month.
  * Keyboard shortcuts: `←` / `→` to step between compiled months, `1`–`6` to switch styles, `Esc` to close.
* **Minimal, Gallery-Like Aesthetic:** Neutral off-white or deep charcoal theme (with automatic `prefers-color-scheme` support), generous whitespace, subtle typography, and zero visual clutter competing with the artwork.

## 7. Deployment Plan

* **Hosting:** Cloudflare Pages or GitHub Pages connected to the `10and30` repository, serving `dist/` on custom domain `10and30.xyz` with automatic HTTPS.
* **Caching:** Configure long-lived cache headers on `tiles/*` and `sprites/*` (with cache-busting query strings or content hashes referenced from `manifest.json`), and short cache TTL on `manifest.json` and `index.html`.
* **Backup & Ownership:** The compiled `dist/` folder is self-contained and can be opened locally or archived as a static folder forever; raw notes remain safely in the separate private notes repository.

## 8. Phased Implementation Roadmap (For Antigravity)

### Phase 1 — Repo Bootstrap & Notes Extractor

* Initialize repo structure, `.gitignore`, `.env.example`, and `config.yaml`.
* Implement `pipeline/extract.py` to read the designated subset of the external private notes repo, parse `YYYY-MM` entries (1–10 items), and compute SHA-256 `source_hash` values.
* Add a dry-run mode (`python pipeline/extract.py --dry-run`) that prints discovered months and hashes without printing raw note text.

### Phase 2 — Dual-Track Distillation & 6-Style Artwork Generation

* Implement `pipeline/distill.py` to generate and cache `.cache/briefs/YYYY-MM.json` with both `mood` (non-representational) and `scene` (anonymized symbolic) sections sharing one emotional arc and palette.
* Author all 6 initial style templates (`colorfield.yaml`, `ink_wash.yaml`, `geometric_light.yaml`, `risograph.yaml`, `woodblock.yaml`, `stained_glass.yaml`).
* Implement `pipeline/generate.py` with incremental hash caching, `--track` / `--style` filtering, 2-candidate generation, and a local `review.html` picker.

### Phase 3 — Post-Processing, Privacy Audit & Sprite Packing

* Implement `pipeline/pack.py` to strip all image metadata, apply per-style `crop_margin` trimming (e.g., 4% on `risograph`), export `1024×1024` `.webp` tiles, pack `128×128` sprite sheets per style, extract dominant hex colors, and emit `dist/manifest.json`.
* Add an automated privacy verification check confirming: (a) no raw note text appears in `dist/`, and (b) exported `.webp` files contain zero EXIF/XMP/text chunks.

### Phase 4 — Static 30×30 Frontend (`site/`)

* Build `index.html`, `styles.css`, and `app.js` reading `manifest.json`.
* Implement the 30×30 grid, Era washes, grouped global style switcher (Abstract / Illustrative / Pure Color), hover tooltip, and lazy-loaded month lightbox with per-month style toggling and keyboard navigation.
* Test with 3–5 real compiled months across all 6 styles plus mock Era backfill to verify visual balance at both desktop and mobile widths.

### Phase 5 — Deployment to `10and30.xyz`

* Connect `dist/` to Cloudflare Pages or GitHub Pages.
* Configure DNS records for `10and30.xyz` and verify HTTPS, sprite-sheet load speed, and metadata cleanliness.

## 9. Day-1 Inputs to Confirm Before Coding

Before starting Phase 1 in Antigravity, confirm these four local configuration details:

1. **Start month (`YYYY-MM`):** Birth month/year to anchor cell `(0, 0)` of the 30×30 grid.
2. **Notes repo extraction rule:** Exact local path to the external notes repo, and whether `10and30` reads a dedicated folder (e.g., `monthly/YYYY-MM.md`), a frontmatter key, or a specific Markdown heading.
3. **Model providers:** Preferred LLM API for Stage 1 (`brief.json`) and image generation API for Stage 2 (e.g., Gemini / Imagen, OpenAI, or Flux).
4. **Optional Eras:** Any broad life chapters (date ranges + public-safe labels) to pre-fill earlier rows of the grid.