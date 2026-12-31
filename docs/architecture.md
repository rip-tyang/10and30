# Architecture

10and30.xyz publishes a static artwork grid with one calendar month per cell.
Local compilation and the deployed browser meet at
[dist/manifest.json](../dist/manifest.json) and its WebP assets. GitHub Pages
runs the [archive checks](../.github/workflows/check.yml) and then uploads the
committed [dist bundle](../dist/) on pushes to `main` through the
[deploy workflow](../.github/workflows/deploy-pages.yml).

## Modules and dependencies

| Area | Responsibility and boundaries |
| --- | --- |
| [pipeline](../pipeline/) | [compile.py](../pipeline/compile.py) orchestrates extraction, distillation, generation, and packing. [auto_update.py](../pipeline/auto_update.py) also calls these stages and can commit and push `dist/` after the audit. |
| [config.yaml](../config.yaml) and [styles](../styles/) | Public inputs to the compiler. Config sets the grid, extraction rules, default style, and model defaults. Each style YAML sets a track, prompt, display metadata, and optional crop. [generate.py](../pipeline/generate.py) resolves active styles and their order for the generator and packer. |
| [site](../site/) | Plain HTML, CSS, and JavaScript. The packer copies the runtime files to `dist/`. The browser consumes public data and does its own rendering with no pipeline or provider dependency. |
| [dist](../dist/) | Checked-in deployment output. The manifest ties style IDs and metadata to sprites and available months. The deploy job uploads this directory. |

## Data flow

1. [extract.py](../pipeline/extract.py) reads external `YYYY-MM.md` files
   using the configured heading, folder, or frontmatter selection. It passes
   selected items and a source hash to [distill.py](../pipeline/distill.py).
2. Distillation sends the selected notes to Gemini and validates the response
   into a private cached brief. Generation combines the brief with style YAML
   and calls Gemini for live images or draws procedural mock images. Candidate
   paths and picks live in the private build cache. The local review sheet
   produces selection arguments for the generator.
3. [pack.py](../pipeline/pack.py) crops and re-encodes the selected candidates,
   writes full-size tiles and per-style sprites, and emits the manifest. The
   manifest separates a month's position in the calendar from its compact slot
   in the sprites. The privacy audit checks metadata and private markers and
   compares against source note text when the source is configured.
4. [app.js](../site/app.js) fetches the manifest at startup. It uses a style's
   sprite geometry for grid thumbnails and loads individual WebP tiles in
   the lightbox. The browser uses the manifest's per-month style availability
   to choose an image or color fallback. [year.js](../site/year.js) filters the
   same manifest by calendar year and style. The gallery links to the full-size
   tiles and composes those images into a PNG in the browser.

Keep extraction and brief data on the compiler side of the manifest boundary.
Coordinate changes to the manifest or asset paths between the packer and the
browser. Coordinate track changes across style YAML, brief and prompt handling,
CLI filters, and the frontend grouping. Preserve style IDs across those layers.

## External systems

- The private Markdown source is a read-only directory outside the worktree.
  [The env example](../.env.example) shows how to configure it.
- Gemini receives selected notes for distillation and composed prompts for live
  image generation through `google-genai`. PyYAML and python-dotenv load local
  configuration. Pillow handles procedural previews and image export.
- GitHub Actions deploys the checked-in static bundle to GitHub Pages. The
  custom domain is set in [site/CNAME](../site/CNAME) and [dist/CNAME](../dist/CNAME).
- On macOS, [install_schedule.sh](../pipeline/install_schedule.sh) registers a
  launchd job for the local updater, which checks the previous month and uses
  Notification Center for outcomes.

## To change X, start at Y

| Change | Start here |
| --- | --- |
| Select a different section of each monthly note | [config.yaml](../config.yaml) for extraction settings, [extract.py](../pipeline/extract.py) for parsing behavior |
| Change anonymization or private brief fields | [distill.py](../pipeline/distill.py), then [generate.py](../pipeline/generate.py) for prompt consumers |
| Adjust Risograph composition or trim | [risograph.yaml](../styles/risograph.yaml), with [generate.py](../pipeline/generate.py) for prompt assembly and [pack.py](../pipeline/pack.py) for crop behavior |
| Adjust per-style candidate choice or review sheet | [generate.py](../pipeline/generate.py) for picks, cache, and review markup |
| Change lightbox keyboard navigation or image sizing | [app.js](../site/app.js) for dialog controls, [styles.css](../site/styles.css) for sizing, [index.html](../site/index.html) for dialog markup and shortcut hints |
| Change the annual gallery or poster download | [year.html](../site/year.html) for the gallery and controls, [year.js](../site/year.js) for filtering and PNG export, [styles.css](../site/styles.css) for layout |
| Change month placement, eras, or the default style | [config.yaml](../config.yaml), [pack.py](../pipeline/pack.py) for manifest fields, [app.js](../site/app.js) for rendering |
| Change the scheduled update time or skip conditions | [install_schedule.sh](../pipeline/install_schedule.sh) for the schedule and installer output, [auto_update.py](../pipeline/auto_update.py) for skip and publish logic, [README.md](../README.md) for the documented schedule and installation command |
| Change Pages publishing or CI checks | [deploy-pages.yml](../.github/workflows/deploy-pages.yml) for publishing, [check.yml](../.github/workflows/check.yml) and [Makefile](../Makefile) for checks |
