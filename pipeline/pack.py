#!/usr/bin/env python3
"""
Stage 4 / Phase 3: Privacy Stripping, Margin Trimming, WebP Tile & Sprite Packing,
manifest.json Emission, and Automated Privacy/Metadata Audit.

For every promoted winner image in `.cache/build_cache.json`:
  1. Re-encodes pixel data from scratch (stripping all EXIF, XMP, ICC, and PNG text chunks).
  2. Applies the style's configured `crop_margin` (e.g. 0.04 on risograph).
  3. Exports `1024x1024` `.webp` lightbox tiles to `dist/tiles/{style_id}/{YYYY-MM}.webp`.
  4. Packs `128x128` thumbnails into one sprite sheet per style (`dist/sprites/{style_id}.webp`).
  5. Extracts dominant hex color per month and writes `dist/manifest.json`.
  6. Copies static frontend files from `site/` into `dist/` if present.
  7. Runs an automated privacy & binary RIFF/WebP metadata audit on `dist/`.
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import math
import shutil
import struct
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from PIL import Image

if str(Path(__file__).resolve().parent.parent) not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from pipeline.extract import (
    REPO_ROOT,
    extract_all_months,
    load_config,
    resolve_source_dir,
)
from pipeline.generate import load_build_cache, load_styles

DIST_DIR = REPO_ROOT / "dist"
SITE_DIR = REPO_ROOT / "site"
TILE_SIZE_FULL = 1024
TILE_SIZE_SPRITE = 128
SPRITE_COLS = 30
FORBIDDEN_WEBP_CHUNKS = {b"EXIF", b"XMP "}


def month_to_index(month: str, start_month: str) -> int:
    """Return 0-based month offset from grid start_month (YYYY-MM)."""
    y, m = (int(x) for x in month.split("-"))
    sy, sm = (int(x) for x in start_month.split("-"))
    return (y - sy) * 12 + (m - sm)


def strip_and_crop(img_path: Path, crop_margin: float) -> Image.Image:
    """Load an image, discard all metadata, and apply center crop_margin."""
    with Image.open(img_path) as src:
        rgb = src.convert("RGB")
        # Reconstruct from raw pixel bytes so zero metadata/info survives.
        clean = Image.frombytes("RGB", rgb.size, rgb.tobytes())

    w, h = clean.size
    if crop_margin > 0.0:
        mx = int(round(w * crop_margin))
        my = int(round(h * crop_margin))
        if (w - 2 * mx) > 16 and (h - 2 * my) > 16:
            clean = clean.crop((mx, my, w - mx, h - my))

    # Ensure 1:1 square center crop if source was slightly non-square
    w, h = clean.size
    if w != h:
        side = min(w, h)
        left = (w - side) // 2
        top = (h - side) // 2
        clean = clean.crop((left, top, left + side, top + side))

    return clean


def extract_dominant_hex(img: Image.Image) -> str:
    """Compute a clean dominant hex color (#rrggbb) for placeholders & Pure Color mode."""
    small = img.resize((48, 48), Image.Resampling.BILINEAR)
    quant = small.quantize(colors=5, method=Image.Quantize.MEDIANCUT)
    palette = quant.getpalette() or []
    counts = sorted(quant.getcolors() or [], reverse=True)
    if not counts or not palette:
        return "#6b7280"

    # Prefer the most frequent non-extreme color when available
    best_rgb = None
    for _, idx in counts:
        r, g, b = palette[idx * 3 : idx * 3 + 3]
        if best_rgb is None:
            best_rgb = (r, g, b)
        lum = 0.299 * r + 0.587 * g + 0.114 * b
        if 24 < lum < 235:
            best_rgb = (r, g, b)
            break

    r, g, b = best_rgb
    return f"#{r:02x}{g:02x}{b:02x}"


def _file_short_hash(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()[:8]


def _copy_site_assets() -> int:
    """Copy static frontend runtime files from site/ into dist/ (excluding Markdown docs)."""
    if not SITE_DIR.exists():
        return 0
    copied = 0
    for item in SITE_DIR.rglob("*"):
        if (
            item.is_file()
            and not item.name.startswith(".")
            and item.suffix.lower() != ".md"
        ):
            rel = item.relative_to(SITE_DIR)
            dest = DIST_DIR / rel
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(item, dest)
            copied += 1
    return copied


def pack_all(config: Optional[dict] = None) -> Dict[str, Any]:
    """Pack all promoted candidates into dist/ tiles, sprite sheets, and manifest.json."""
    if config is None:
        config = load_config()

    grid_cfg = config.get("grid", {})
    start_month = grid_cfg.get("start_month", "2023-01")
    grid_cols = int(grid_cfg.get("columns", 30))
    grid_rows = int(grid_cfg.get("rows", 30))
    allow_bonus = bool(grid_cfg.get("allow_bonus_rows", True))
    default_style = config.get("default_style", "colorfield")
    eras = config.get("eras", [])

    styles = load_styles()
    style_map = {s["id"]: s for s in styles}
    cache = load_build_cache()
    entries = cache.get("entries", {})

    # Remove stale dist/ outputs belonging to deactivated styles
    sprites_dir = DIST_DIR / "sprites"
    tiles_dir = DIST_DIR / "tiles"
    if sprites_dir.exists():
        for sp in sprites_dir.glob("*.webp"):
            if sp.stem not in style_map:
                sp.unlink()
    if tiles_dir.exists():
        for td in tiles_dir.iterdir():
            if td.is_dir() and td.name not in style_map:
                shutil.rmtree(td)

    # Group valid entries by month
    months_entries: Dict[str, Dict[str, Dict[str, Any]]] = {}
    for entry in entries.values():
        m = entry["month"]
        sid = entry["style_id"]
        if sid not in style_map:
            continue
        cands = entry.get("candidates", [])
        sel_idx = int(entry.get("selected_index", 0))
        if not cands or sel_idx < 0 or sel_idx >= len(cands):
            continue
        cand_path = REPO_ROOT / cands[sel_idx]
        if not cand_path.exists():
            continue
        months_entries.setdefault(m, {})[sid] = {
            "path": cand_path,
            "entry": entry,
        }

    compiled_months = sorted(months_entries.keys())
    DIST_DIR.mkdir(parents=True, exist_ok=True)
    sprites_dir = DIST_DIR / "sprites"
    tiles_dir = DIST_DIR / "tiles"
    sprites_dir.mkdir(parents=True, exist_ok=True)
    tiles_dir.mkdir(parents=True, exist_ok=True)

    # Assign compact sprite slots (0..N-1) so sprite sheets stay small and fast
    sprite_slots: Dict[str, Tuple[int, int]] = {}
    for slot_idx, m in enumerate(compiled_months):
        sprite_slots[m] = (slot_idx % SPRITE_COLS, slot_idx // SPRITE_COLS)

    sprite_rows = max(1, math.ceil(max(1, len(compiled_months)) / SPRITE_COLS))

    # Prepare one sprite canvas per style
    sprite_canvases: Dict[str, Image.Image] = {}
    sprite_populated: Dict[str, int] = {}
    for st in styles:
        sid = st["id"]
        sprite_canvases[sid] = Image.new(
            "RGB",
            (SPRITE_COLS * TILE_SIZE_SPRITE, sprite_rows * TILE_SIZE_SPRITE),
            (0, 0, 0),
        )
        sprite_populated[sid] = 0

    manifest_months: Dict[str, Any] = {}
    tiles_written = 0

    for m in compiled_months:
        col, row = sprite_slots[m]
        available_styles: List[str] = []
        month_colors: Dict[str, str] = {}

        for st in styles:
            sid = st["id"]
            if sid not in months_entries[m]:
                continue
            src_path = months_entries[m][sid]["path"]
            clean_img = strip_and_crop(src_path, crop_margin=st["crop_margin"])

            # Full-res 1024x1024 WebP tile (metadata-free)
            full_tile = clean_img.resize(
                (TILE_SIZE_FULL, TILE_SIZE_FULL), Image.Resampling.LANCZOS
            )
            style_tile_dir = tiles_dir / sid
            style_tile_dir.mkdir(parents=True, exist_ok=True)
            tile_out = style_tile_dir / f"{m}.webp"
            full_tile.save(tile_out, format="WEBP", quality=88, method=6)
            tiles_written += 1

            # 128x128 thumbnail into style sprite sheet
            thumb = clean_img.resize(
                (TILE_SIZE_SPRITE, TILE_SIZE_SPRITE), Image.Resampling.LANCZOS
            )
            sprite_canvases[sid].paste(thumb, (col * TILE_SIZE_SPRITE, row * TILE_SIZE_SPRITE))
            sprite_populated[sid] += 1

            month_colors[sid] = extract_dominant_hex(thumb)
            available_styles.append(sid)

        dominant_color = month_colors.get(default_style) or (
            next(iter(month_colors.values())) if month_colors else "#6b7280"
        )
        manifest_months[m] = {
            "index": month_to_index(m, start_month),
            "spritePos": [col, row],
            "color": dominant_color,
            "styles": available_styles,
        }

    # Export per-style sprite sheets (metadata-free WebP)
    manifest_styles: List[Dict[str, Any]] = []
    for st in styles:
        sid = st["id"]
        sprite_out = sprites_dir / f"{sid}.webp"
        # Save clean pixel-only WebP sprite sheet
        canvas = sprite_canvases[sid]
        clean_canvas = Image.frombytes("RGB", canvas.size, canvas.tobytes())
        clean_canvas.save(sprite_out, format="WEBP", quality=85, method=6)
        vhash = _file_short_hash(sprite_out)
        manifest_styles.append(
            {
                "id": sid,
                "track": st["track"],
                "label": st["label"],
                "description": st["description"],
                "sprite": f"sprites/{sid}.webp?v={vhash}",
                "tileSize": TILE_SIZE_SPRITE,
                "spriteCols": SPRITE_COLS,
                "spriteRows": sprite_rows,
            }
        )

    manifest: Dict[str, Any] = {
        "version": 1,
        "generatedAt": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "grid": {
            "columns": grid_cols,
            "rows": grid_rows,
            "startMonth": start_month,
            "allowBonusRows": allow_bonus,
        },
        "defaultStyle": default_style,
        "styles": manifest_styles,
        "eras": eras,
        "months": manifest_months,
    }

    manifest_path = DIST_DIR / "manifest.json"
    with manifest_path.open("w", encoding="utf-8") as f:
        json.dump(manifest, f, indent=2, ensure_ascii=False)
        f.write("\n")

    copied_site = _copy_site_assets()
    # Ensure GitHub Pages serves dist/ directly without Jekyll processing
    (DIST_DIR / ".nojekyll").write_text("", encoding="utf-8")
    print(
        f"Packed {len(compiled_months)} month(s), {tiles_written} full-res WebP tile(s), "
        f"{len(manifest_styles)} sprite sheet(s), and {copied_site} static site file(s) -> dist/"
    )
    return manifest


def _inspect_webp_chunks(path: Path) -> List[bytes]:
    """Parse binary RIFF/WEBP container and return all FourCC chunk IDs."""
    data = path.read_bytes()
    if len(data) < 12 or data[0:4] != b"RIFF" or data[8:12] != b"WEBP":
        raise ValueError(f"Not a valid RIFF/WEBP file: {path}")
    chunks: List[bytes] = []
    offset = 12
    n = len(data)
    while offset + 8 <= n:
        fourcc = data[offset : offset + 4]
        size = struct.unpack_from("<I", data, offset + 4)[0]
        chunks.append(fourcc)
        offset += 8 + size + (size & 1)
    return chunks


def audit_dist(config: Optional[dict] = None, source_override: Optional[str] = None) -> bool:
    """Automated privacy & metadata audit of dist/.

    Verifies:
      1. Every `.webp` file in `dist/` has ZERO EXIF, XMP, or text/metadata chunks.
      2. No raw note text or forbidden private paths appear in any text/JSON file in `dist/`.
    """
    if config is None:
        config = load_config()

    errors: List[str] = []
    webp_files = sorted(DIST_DIR.rglob("*.webp"))

    # 1. Binary & Pillow metadata check on every exported .webp
    for wf in webp_files:
        chunks = _inspect_webp_chunks(wf)
        bad_chunks = [c.decode("ascii", errors="replace") for c in chunks if c in FORBIDDEN_WEBP_CHUNKS]
        if bad_chunks:
            errors.append(f"{wf.relative_to(REPO_ROOT)}: forbidden RIFF chunks {bad_chunks}")
        with Image.open(wf) as im:
            leaked_keys = [k for k in im.info.keys() if k.lower() in {"exif", "xmp", "comment", "icc_profile"}]
            if leaked_keys:
                errors.append(f"{wf.relative_to(REPO_ROOT)}: Pillow metadata keys {leaked_keys}")

    # 2. Reject any stray Markdown/repo guidance files inside dist/
    for md_file in sorted(DIST_DIR.rglob("*.md")):
        errors.append(
            f"{md_file.relative_to(REPO_ROOT)}: repository Markdown file must not be published in dist/"
        )

    # 3. Text/JSON privacy scan against raw notes & private strings
    text_exts = {".json", ".html", ".css", ".js", ".txt", ".xml", ".svg"}
    dist_texts: List[Tuple[Path, str]] = []
    for f in sorted(DIST_DIR.rglob("*")):
        if f.is_file() and f.suffix.lower() in text_exts:
            dist_texts.append((f, f.read_text(encoding="utf-8", errors="ignore")))

    forbidden_markers = ["/Users/", ".cache/", "obsidian-notes", "NOTES_SOURCE_DIR", "GEMINI_API_KEY"]
    for path, content in dist_texts:
        for marker in forbidden_markers:
            if marker in content:
                errors.append(f"{path.relative_to(REPO_ROOT)}: contains forbidden private marker {marker!r}")

    notes_checked = 0
    try:
        source_dir = resolve_source_dir(source_override)
        months_notes = extract_all_months(source_dir, config)
        for notes in months_notes.values():
            for item in notes.items:
                notes_checked += 1
                # Only check substantive strings (>= 12 chars) to avoid false positives on common words
                needle = item.strip()
                if len(needle) < 12:
                    continue
                for path, content in dist_texts:
                    if needle in content:
                        errors.append(
                            f"{path.relative_to(REPO_ROOT)}: raw note text match detected "
                            f"(month {notes.month}, length={len(needle)})"
                        )
    except (ValueError, FileNotFoundError):
        print("[audit] Note: NOTES_SOURCE_DIR unavailable; skipped live note-text cross-check.")

    if errors:
        print("PRIVACY / METADATA AUDIT FAILED:")
        for err in errors:
            print(f"  - {err}")
        return False

    print(
        f"PRIVACY / METADATA AUDIT PASSED: "
        f"{len(webp_files)} .webp file(s) verified metadata-free (0 EXIF/XMP/text chunks); "
        f"{len(dist_texts)} text/JSON file(s) scanned against {notes_checked} raw note item(s) (0 leaks)."
    )
    return True


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        description="Stage 4: Strip metadata, crop, export WebP tiles/sprites, manifest.json & audit."
    )
    parser.add_argument("--config", type=Path, default=REPO_ROOT / "config.yaml")
    parser.add_argument("--source", help="Override NOTES_SOURCE_DIR for privacy audit.")
    parser.add_argument(
        "--audit-only",
        action="store_true",
        help="Run only the privacy & metadata audit against existing dist/.",
    )
    args = parser.parse_args(argv)

    config = load_config(args.config)
    if not args.audit_only:
        pack_all(config=config)

    ok = audit_dist(config=config, source_override=args.source)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
