#!/usr/bin/env python3
"""
Stage 2-3: Style-Locked Artwork Generation, Incremental Hash Caching & Local Review Picker.

Composes track-specific prompts from `.cache/briefs/YYYY-MM.json` and `styles/*.yaml`,
generates candidate 1:1 artworks into `.cache/candidates/YYYY-MM/`, tracks SHA-256
hashes in `.cache/build_cache.json`, and builds a local gitignored `review.html`
contact sheet for picking winners.

Supports:
  - `--track abstract|narrative`
  - `--style <style_id>`
  - `--month YYYY-MM`
  - `--candidates N` (default from config.yaml = 2)
  - `--mock` (deterministic Pillow procedural previews for offline/pre-billing testing)
  - `--pick YYYY-MM:style_id=1` (1-indexed candidate selection)
  - `--review-only` (rebuild review.html without generating)
"""

from __future__ import annotations

import argparse
import hashlib
import html
import io
import json
import math
import os
import random
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import yaml
from dotenv import load_dotenv
from PIL import Image, ImageDraw, ImageFilter

if str(Path(__file__).resolve().parent.parent) not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from pipeline.distill import (
    BRIEFS_DIR,
    CACHE_DIR,
    compute_brief_hash,
    load_cached_brief,
)
from pipeline.extract import REPO_ROOT, load_config

STYLES_DIR = REPO_ROOT / "styles"
CANDIDATES_DIR = CACHE_DIR / "candidates"
BUILD_CACHE_PATH = CACHE_DIR / "build_cache.json"
REVIEW_HTML_PATH = REPO_ROOT / "review.html"

DEFAULT_STYLE_ORDER = [
    "colorfield",
    "ink_wash",
    "geometric_light",
    "risograph",
    "woodblock",
    "stained_glass",
    "ghibli_gouache",
    "ligne_claire",
]

# Keyword -> RGB palette mapping used only for --mock procedural previews
COLOR_WORDS: Dict[str, Tuple[int, int, int]] = {
    "indigo": (46, 58, 92),
    "slate": (79, 98, 114),
    "navy": (28, 42, 68),
    "midnight": (24, 32, 54),
    "cobalt": (44, 82, 148),
    "cerulean": (74, 134, 178),
    "blue": (66, 108, 152),
    "teal": (48, 112, 118),
    "cyan": (84, 154, 168),
    "sage": (124, 148, 126),
    "moss": (86, 108, 82),
    "pine": (46, 78, 66),
    "olive": (118, 122, 74),
    "emerald": (42, 118, 92),
    "forest": (42, 74, 58),
    "green": (78, 122, 94),
    "amber": (208, 148, 72),
    "ochre": (196, 142, 64),
    "gold": (212, 172, 86),
    "honey": (218, 166, 84),
    "yellow": (222, 192, 102),
    "vermilion": (198, 74, 52),
    "terracotta": (184, 96, 68),
    "rust": (162, 76, 54),
    "coral": (214, 118, 96),
    "crimson": (158, 46, 58),
    "rose": (188, 122, 128),
    "blush": (216, 174, 170),
    "red": (176, 64, 58),
    "plum": (98, 56, 88),
    "violet": (106, 82, 134),
    "lavender": (164, 152, 188),
    "charcoal": (48, 50, 56),
    "ink": (34, 38, 46),
    "ash": (148, 150, 154),
    "mist": (194, 206, 214),
    "fog": (186, 194, 200),
    "silver": (188, 194, 202),
    "linen": (234, 226, 212),
    "cream": (240, 232, 214),
    "ivory": (242, 238, 226),
    "sand": (212, 194, 164),
    "warm": (204, 142, 92),
    "twilight": (64, 72, 114),
    "dusk": (108, 88, 116),
    "dawn": (224, 172, 144),
    "snow": (236, 240, 244),
    "earth": (132, 98, 74),
    "wood": (138, 96, 66),
    "copper": (182, 108, 70),
    "jade": (68, 136, 116),
}


def load_styles(
    track_filter: Optional[str] = None,
    style_filter: Optional[str] = None,
    include_inactive: bool = False,
) -> List[Dict[str, Any]]:
    """Load active style YAML templates from styles/, with SHA-256 style_hash."""
    if not STYLES_DIR.exists():
        raise FileNotFoundError(f"Styles directory not found: {STYLES_DIR}")

    raw_styles: Dict[str, Dict[str, Any]] = {}
    for path in sorted(STYLES_DIR.glob("*.yaml")):
        raw_bytes = path.read_bytes()
        data = yaml.safe_load(raw_bytes) or {}
        is_active = bool(data.get("active", True))
        if not include_inactive and not is_active:
            continue
        style_id = data.get("id") or path.stem
        data["id"] = style_id
        data["active"] = is_active
        data["style_hash"] = f"sha256:{hashlib.sha256(raw_bytes).hexdigest()}"
        data["crop_margin"] = float(data.get("crop_margin", 0.0))
        raw_styles[style_id] = data

    ordered_ids = [sid for sid in DEFAULT_STYLE_ORDER if sid in raw_styles]
    for sid in sorted(raw_styles):
        if sid not in ordered_ids:
            ordered_ids.append(sid)

    styles = [raw_styles[sid] for sid in ordered_ids]

    if track_filter:
        styles = [s for s in styles if s.get("track") == track_filter]
    if style_filter:
        styles = [s for s in styles if s.get("id") == style_filter]
        if not styles:
            available = ", ".join(ordered_ids)
            raise ValueError(f"Unknown style {style_filter!r}. Available: {available}")

    return styles


def load_build_cache() -> Dict[str, Any]:
    if not BUILD_CACHE_PATH.exists():
        return {"version": 1, "entries": {}}
    try:
        with BUILD_CACHE_PATH.open("r", encoding="utf-8") as f:
            data = json.load(f)
        if "entries" not in data:
            data["entries"] = {}
        return data
    except (OSError, json.JSONDecodeError):
        return {"version": 1, "entries": {}}


def save_build_cache(cache: Dict[str, Any]) -> None:
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    with BUILD_CACHE_PATH.open("w", encoding="utf-8") as f:
        json.dump(cache, f, indent=2, ensure_ascii=False)
        f.write("\n")


def resolve_image_model(config: dict) -> str:
    load_dotenv(REPO_ROOT / ".env")
    return (
        os.environ.get("IMAGE_MODEL", "").strip()
        or config.get("models", {}).get("image_model", "gemini-3.1-flash-image")
    )


def compose_prompt(brief: Dict[str, Any], style: Dict[str, Any], candidate_idx: int) -> str:
    """Build a style-locked, track-appropriate prompt from brief + style template."""
    shared = brief["shared"]
    palette = ", ".join(shared["palette"])
    keywords = ", ".join(shared["mood_keywords"])
    arc = shared["emotional_arc"]
    track = style["track"]

    variation_hint = (
        "Primary balanced composition."
        if candidate_idx == 0
        else "Alternative subtle compositional variation with shifted luminous emphasis."
    )

    if track == "abstract":
        mood = brief["mood"]
        v = mood["vectors"]
        subject_block = (
            f"EMOTIONAL RESONANCE: {arc}\n"
            f"MOOD KEYWORDS: {keywords}\n"
            f"COLOR PALETTE: {palette}\n"
            f"AFFECTIVE PROFILE: valence={v['valence']:.2f}, energy={v['energy']:.2f}, "
            f"warmth={v['warmth']:.2f}, density={v['density']:.2f}, tension={v['tension']:.2f}\n"
            f"MOVEMENT: {mood['movement']}\n"
            f"TEXTURE FEEL: {mood['texture_feel']}"
        )
    elif track == "chronicle":
        ch = brief.get("chronicle") or {}
        people = "; ".join(ch.get("people") or [])
        activities = "; ".join(ch.get("activities") or [])
        objects_places = "; ".join(ch.get("objects_and_places") or [])
        subject_block = (
            f"EMOTIONAL TONE: {arc} ({keywords})\n"
            f"COLOR PALETTE: {palette}\n"
            f"LIVED-IN SETTING: {ch.get('setting', brief['scene']['hero_setting'])}\n"
            f"PEOPLE TO DEPICT: {people or 'a quiet candid figure'}\n"
            f"ACTIVITIES HAPPENING: {activities or 'everyday quiet moments'}\n"
            f"SPECIFIC OBJECTS & PLACES TO INCLUDE: {objects_places or '; '.join(brief['scene']['symbolic_motifs'])}\n"
            f"STORYBOOK COMPOSITION: {ch.get('composition', brief['scene']['composition_focus'])}"
        )
    else:
        scene = brief["scene"]
        motifs = "; ".join(scene["symbolic_motifs"])
        subject_block = (
            f"EMOTIONAL TONE: {arc} ({keywords})\n"
            f"COLOR PALETTE: {palette}\n"
            f"UNIFIED SETTING: {scene['hero_setting']}\n"
            f"WOVEN SYMBOLIC MOTIFS: {motifs}\n"
            f"LIGHTING: {scene['lighting']}\n"
            f"COMPOSITION FOCUS: {scene['composition_focus']}"
        )

    return (
        f"STYLE MEDIUM:\n{style['medium_anchor'].strip()}\n\n"
        f"SUBJECT & ATMOSPHERE:\n{subject_block}\n\n"
        f"COMPOSITION RULES:\n{style['composition_rules'].strip()}\n"
        f"VARIATION NOTE: {variation_hint}\n\n"
        f"STRICT NEGATIVE CONSTRAINTS:\n{style['negative_constraints'].strip()}"
    )


def _generate_live_image(prompt: str, model: str) -> Image.Image:
    """Call Gemini native image generation or Imagen API and return a PIL Image."""
    from google import genai
    from google.genai import types

    load_dotenv(REPO_ROOT / ".env")
    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not api_key:
        raise ValueError("GEMINI_API_KEY is not set in .env.")
    client = genai.Client(api_key=api_key)

    if "imagen" in model.lower():
        resp = client.models.generate_images(
            model=model,
            prompt=prompt,
            config=types.GenerateImagesConfig(
                number_of_images=1,
                aspect_ratio="1:1",
            ),
        )
        img_bytes = resp.generated_images[0].image.image_bytes
        return Image.open(io.BytesIO(img_bytes)).convert("RGB")

    resp = client.models.generate_content(
        model=model,
        contents=prompt,
        config=types.GenerateContentConfig(
            response_modalities=["IMAGE"],
            image_config=types.ImageConfig(aspect_ratio="1:1"),
        ),
    )
    for cand in resp.candidates or []:
        for part in getattr(cand.content, "parts", []) or []:
            inline = getattr(part, "inline_data", None)
            if inline and getattr(inline, "data", None):
                return Image.open(io.BytesIO(inline.data)).convert("RGB")
    raise RuntimeError(f"Model {model} returned no image payload.")


def _palette_to_rgb(palette: List[str], seed: int) -> List[Tuple[int, int, int]]:
    rng = random.Random(seed)
    colors: List[Tuple[int, int, int]] = []
    for entry in palette:
        low = entry.lower()
        matched = [rgb for word, rgb in COLOR_WORDS.items() if word in low]
        if matched:
            r = sum(c[0] for c in matched) // len(matched)
            g = sum(c[1] for c in matched) // len(matched)
            b = sum(c[2] for c in matched) // len(matched)
            # Subtle deterministic jitter
            colors.append((
                max(0, min(255, r + rng.randint(-12, 12))),
                max(0, min(255, g + rng.randint(-12, 12))),
                max(0, min(255, b + rng.randint(-12, 12))),
            ))
        else:
            colors.append((rng.randint(55, 200), rng.randint(60, 195), rng.randint(70, 205)))
    while len(colors) < 4:
        colors.append((rng.randint(60, 190), rng.randint(70, 190), rng.randint(80, 200)))
    return colors[:4]


def _blend(c1: Tuple[int, int, int], c2: Tuple[int, int, int], t: float) -> Tuple[int, int, int]:
    return (
        int(c1[0] + (c2[0] - c1[0]) * t),
        int(c1[1] + (c2[1] - c1[1]) * t),
        int(c1[2] + (c2[2] - c1[2]) * t),
    )


def _generate_mock_image(
    brief: Dict[str, Any],
    style: Dict[str, Any],
    candidate_idx: int,
    size: int = 1024,
) -> Image.Image:
    """Generate a deterministic, style-distinct procedural preview (no API call)."""
    sid = style["id"]
    seed_bytes = hashlib.sha256(f"{brief['month']}:{sid}:{candidate_idx}".encode()).digest()
    seed = int.from_bytes(seed_bytes[:8], "big")
    rng = random.Random(seed)

    colors = _palette_to_rgb(brief["shared"]["palette"], seed)
    if candidate_idx % 2 == 1:
        colors = [colors[1], colors[0], colors[2], colors[3]]
    v = brief["mood"]["vectors"]
    c0, c1, c2, c3 = colors

    img = Image.new("RGB", (size, size), c3)
    draw = ImageDraw.Draw(img, "RGBA")

    if sid == "colorfield":
        # Soft Rothko-like horizontal translucent pigment bands
        for y in range(size):
            t = y / (size - 1)
            col = _blend(c0, c1, t)
            draw.line([(0, y), (size, y)], fill=col)
        bands = [
            (0.08, 0.44, c0, 205),
            (0.36, 0.74, c2, 185),
            (0.66, 0.94, c1, 210),
        ]
        for y0, y1, col, alpha in bands:
            pad = int(size * rng.uniform(0.03, 0.08))
            draw.rectangle(
                [pad, int(size * y0), size - pad, int(size * y1)],
                fill=(*col, alpha),
            )
        img = img.filter(ImageFilter.GaussianBlur(radius=size * 0.045))

    elif sid == "ink_wash":
        # Warm washi paper with drifting sumi ink & mineral clouds
        base = _blend(c3, (238, 233, 222), 0.72)
        img = Image.new("RGB", (size, size), base)
        draw = ImageDraw.Draw(img, "RGBA")
        ink = _blend(c0, (32, 38, 48), 0.55)
        for _ in range(9):
            cx = rng.randint(int(size * 0.1), int(size * 0.9))
            cy = rng.randint(int(size * 0.1), int(size * 0.9))
            rx = int(size * rng.uniform(0.16, 0.36))
            ry = int(size * rng.uniform(0.08, 0.22))
            col = ink if rng.random() < 0.65 else c2
            alpha = rng.randint(45, 125)
            draw.ellipse([cx - rx, cy - ry, cx + rx, cy + ry], fill=(*col, alpha))
        img = img.filter(ImageFilter.GaussianBlur(radius=size * 0.04))

    elif sid == "geometric_light":
        # Nested Turrell / Albers glowing rectangles
        img = Image.new("RGB", (size, size), c0)
        draw = ImageDraw.Draw(img, "RGBA")
        steps = [
            (0.08, c1, 235),
            (0.20, c2, 225),
            (0.33, _blend(c2, c3, 0.6), 215),
        ]
        offset_x = int(size * (0.04 if candidate_idx == 0 else -0.04))
        for frac, col, alpha in steps:
            m = int(size * frac)
            draw.rectangle(
                [m + offset_x, m, size - m + offset_x, size - m],
                fill=(*col, alpha),
            )
        img = img.filter(ImageFilter.GaussianBlur(radius=size * 0.018))

    elif sid == "risograph":
        # Limited 4-ink bold graphic silhouettes + intentional 3.5% paper border to test crop_margin
        paper = (244, 238, 224)
        img = Image.new("RGB", (size, size), paper)
        draw = ImageDraw.Draw(img, "RGBA")
        margin = int(size * 0.032)
        draw.rectangle([margin, margin, size - margin, size - margin], fill=(*c0, 235))
        # Sun/moon disc
        r = int(size * rng.uniform(0.14, 0.22))
        cx = int(size * rng.uniform(0.32, 0.68))
        cy = int(size * rng.uniform(0.25, 0.42))
        draw.ellipse([cx - r, cy - r, cx + r, cy + r], fill=(*c2, 230))
        # Rolling graphic hills + silhouette arch
        draw.polygon(
            [
                (margin, int(size * 0.68)),
                (int(size * 0.38), int(size * 0.48)),
                (int(size * 0.72), int(size * 0.64)),
                (size - margin, int(size * 0.52)),
                (size - margin, size - margin),
                (margin, size - margin),
            ],
            fill=(*c1, 220),
        )
        # Halftone dot grid accent
        step = 28
        for x in range(margin + 14, size - margin, step):
            for y in range(margin + 14, int(size * 0.55), step):
                draw.ellipse([x - 3, y - 3, x + 3, y + 3], fill=(*c3, 55))

    elif sid == "woodblock":
        # Shin-Hanga sky bokashi gradient + dark sumi horizon silhouettes
        for y in range(size):
            t = y / (size - 1)
            col = _blend(c0, c2, t) if t < 0.6 else _blend(c2, c1, (t - 0.6) / 0.4)
            draw.line([(0, y), (size, y)], fill=col)
        # Distant ridge
        ridge_y = int(size * (0.54 + 0.08 * (1 - v["energy"])))
        pts = [(0, size), (0, ridge_y)]
        for i in range(1, 7):
            px = int(size * i / 6)
            py = ridge_y + int(math.sin(i * 1.4 + candidate_idx) * size * 0.07)
            pts.append((px, py))
        pts.append((size, size))
        draw.polygon(pts, fill=(*_blend(c0, (28, 34, 46), 0.5), 235))
        # Crisp sumi outline + reflection bars
        sumi = (24, 28, 36, 230)
        draw.line(pts[1:-1], fill=sumi, width=5)
        for y in range(int(size * 0.74), size, 26):
            w = rng.randint(int(size * 0.15), int(size * 0.45))
            x0 = rng.randint(int(size * 0.1), size - w - int(size * 0.1))
            draw.line([(x0, y), (x0 + w, y)], fill=(*c3, 120), width=4)

    elif sid == "stained_glass":
        # Jewel-toned polygonal glass panels with dark charcoal leading
        img = Image.new("RGB", (size, size), c0)
        draw = ImageDraw.Draw(img, "RGBA")
        lead = (26, 28, 34, 255)
        grid_n = 5
        cell = size // grid_n
        pts_grid = []
        for gy in range(grid_n + 1):
            row = []
            for gx in range(grid_n + 1):
                jx = 0 if gx in (0, grid_n) else rng.randint(-cell // 4, cell // 4)
                jy = 0 if gy in (0, grid_n) else rng.randint(-cell // 4, cell // 4)
                row.append((gx * cell + jx, gy * cell + jy))
            pts_grid.append(row)
        palette_glass = [c0, c1, c2, _blend(c2, c3, 0.45)]
        for gy in range(grid_n):
            for gx in range(grid_n):
                poly = [
                    pts_grid[gy][gx],
                    pts_grid[gy][gx + 1],
                    pts_grid[gy + 1][gx + 1],
                    pts_grid[gy + 1][gx],
                ]
                col = palette_glass[(gx + gy + candidate_idx + rng.randint(0, 1)) % len(palette_glass)]
                draw.polygon(poly, fill=(*col, 240), outline=lead)
                draw.line(poly + [poly[0]], fill=lead, width=10)
        # Central luminous medallion
        cr = int(size * 0.22)
        cx, cy = size // 2, size // 2
        draw.ellipse([cx - cr, cy - cr, cx + cr, cy + cr], fill=(*c2, 225), outline=lead, width=12)

    elif sid == "ghibli_gouache":
        # Warm storybook gouache sky, soft foliage silhouettes, glowing cottage window & path
        for y in range(size):
            t = y / (size - 1)
            col = _blend(c3, c2, t * 0.85) if t < 0.55 else _blend(c2, c1, (t - 0.55) / 0.45)
            draw.line([(0, y), (size, y)], fill=col)
        # Soft gouache clouds
        for _ in range(5):
            cx = rng.randint(int(size * 0.15), int(size * 0.85))
            cy = rng.randint(int(size * 0.12), int(size * 0.38))
            rx = int(size * rng.uniform(0.12, 0.24))
            ry = int(size * rng.uniform(0.05, 0.10))
            draw.ellipse([cx - rx, cy - ry, cx + rx, cy + ry], fill=(250, 245, 234, 175))
        # Rolling painted meadow & warm path
        draw.pieslice(
            [-int(size * 0.2), int(size * 0.48), int(size * 1.2), int(size * 1.35)],
            180,
            360,
            fill=(*_blend(c1, (92, 128, 96), 0.45), 240),
        )
        # Two tiny warm silhouettes walking together
        for dx, h_frac in [(-24, 0.11), (18, 0.10)]:
            px = size // 2 + dx + (35 if candidate_idx == 1 else -20)
            py = int(size * 0.66)
            hh = int(size * h_frac)
            draw.ellipse([px - 14, py - hh - 26, px + 14, py - hh + 2], fill=(*c0, 235))
            draw.rounded_rectangle([px - 18, py - hh, px + 18, py], radius=10, fill=(*c0, 235))
        img = img.filter(ImageFilter.GaussianBlur(radius=size * 0.004))

    elif sid == "ligne_claire":
        # Crisp ink-and-watercolor editorial vignette tableau on warm cream paper
        paper = (247, 243, 234)
        img = Image.new("RGB", (size, size), paper)
        draw = ImageDraw.Draw(img, "RGBA")
        ink = (38, 42, 48, 235)
        # Isometric / architectural memory planes with flat translucent watercolor fills
        tiles = [
            ([80, 120, 480, 460], c0),
            ([520, 90, 940, 420], c2),
            ([110, 510, 560, 910], c1),
            ([600, 470, 930, 890], _blend(c2, c3, 0.35)),
        ]
        for box, col in tiles:
            shift = 20 if candidate_idx == 1 else 0
            b = [box[0] + shift, box[1], box[2] + shift, box[3]]
            draw.rounded_rectangle(b, radius=24, fill=(*col, 130), outline=ink, width=4)
        # Connecting delicate ink path
        draw.line(
            [(280, 290), (540, 460), (740, 680)],
            fill=ink,
            width=4,
        )

    else:
        # Generic fallback for any future custom style
        for y in range(size):
            col = _blend(c0, c2, y / (size - 1))
            draw.line([(0, y), (size, y)], fill=col)

    return img


def generate_review_html(cache: Dict[str, Any], styles: List[Dict[str, Any]]) -> Path:
    """Build local, gitignored review.html contact sheet for picking candidates."""
    style_map = {s["id"]: s for s in styles}
    entries = cache.get("entries", {})

    months_grouped: Dict[str, List[Dict[str, Any]]] = {}
    for entry in entries.values():
        months_grouped.setdefault(entry["month"], []).append(entry)

    style_order = {s["id"]: idx for idx, s in enumerate(styles)}

    sections_html: List[str] = []
    for month in sorted(months_grouped.keys(), reverse=True):
        brief = load_cached_brief(month) or {}
        shared = brief.get("shared", {})
        arc = html.escape(shared.get("emotional_arc", ""))
        palette = " · ".join(html.escape(c) for c in shared.get("palette", []))

        month_entries = sorted(
            months_grouped[month],
            key=lambda e: style_order.get(e["style_id"], 999),
        )

        cards_html: List[str] = []
        for entry in month_entries:
            sid = entry["style_id"]
            if sid not in style_map:
                continue
            st = style_map[sid]
            track_name = st.get("track", "abstract")
            track_label = (
                "Abstract"
                if track_name == "abstract"
                else ("Chronicle" if track_name == "chronicle" else "Illustrative")
            )
            mock_badge = '<span class="badge mock">mock</span>' if entry.get("mock") else ""
            sel_idx = int(entry.get("selected_index", 0))

            cands_html: List[str] = []
            for idx, rel_path in enumerate(entry.get("candidates", [])):
                selected_cls = "selected" if idx == sel_idx else ""
                img_src = html.escape(rel_path)
                key_attr = html.escape(f"{month}:{sid}")
                cands_html.append(
                    f"""
                    <button type="button" class="cand {selected_cls}"
                            data-key="{key_attr}" data-idx="{idx + 1}"
                            onclick="selectCand(this)">
                      <img src="{img_src}" alt="{html.escape(month)} {html.escape(sid)} candidate {idx + 1}" loading="lazy">
                      <span class="cand-label">Candidate {idx + 1}</span>
                    </button>
                    """
                )

            cards_html.append(
                f"""
                <div class="style-card">
                  <div class="style-head">
                    <span class="track-pill {html.escape(st.get('track', 'abstract'))}">{track_label}</span>
                    <strong>{html.escape(st.get('label', sid))}</strong>
                    {mock_badge}
                  </div>
                  <div class="cand-row">
                    {''.join(cands_html)}
                  </div>
                </div>
                """
            )

        sections_html.append(
            f"""
            <section class="month-block">
              <header class="month-head">
                <h2>{html.escape(month)}</h2>
                <p class="arc">{arc}</p>
                <p class="palette">{palette}</p>
              </header>
              <div class="style-grid">
                {''.join(cards_html)}
              </div>
            </section>
            """
        )

    doc = f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>10and30 — Local Candidate Review</title>
  <style>
    :root {{
      --bg: #f7f6f2;
      --card: #ffffff;
      --ink: #1e1f22;
      --muted: #666a73;
      --border: #e4e2db;
      --accent: #2f5d62;
    }}
    @media (prefers-color-scheme: dark) {{
      :root {{
        --bg: #131417;
        --card: #1c1e23;
        --ink: #ecebe6;
        --muted: #989da8;
        --border: #2c2f37;
        --accent: #7fb3b8;
      }}
    }}
    * {{ box-sizing: border-box; }}
    body {{
      margin: 0;
      padding: 2rem 2rem 6rem;
      font-family: -apple-system, BlinkMacSystemFont, "Inter", "Segoe UI", sans-serif;
      background: var(--bg);
      color: var(--ink);
    }}
    h1 {{ margin: 0 0 0.25rem; font-size: 1.5rem; font-weight: 600; }}
    .sub {{ margin: 0 0 2rem; color: var(--muted); font-size: 0.92rem; }}
    .month-block {{ margin-bottom: 3rem; }}
    .month-head {{ margin-bottom: 1rem; border-bottom: 1px solid var(--border); padding-bottom: 0.75rem; }}
    .month-head h2 {{ margin: 0 0 0.25rem; font-size: 1.25rem; }}
    .arc {{ margin: 0; font-size: 0.95rem; }}
    .palette {{ margin: 0.25rem 0 0; font-size: 0.82rem; color: var(--muted); }}
    .style-grid {{
      display: grid;
      grid-template-columns: repeat(auto-fill, minmax(360px, 1fr));
      gap: 1.25rem;
    }}
    .style-card {{
      background: var(--card);
      border: 1px solid var(--border);
      border-radius: 10px;
      padding: 0.9rem;
    }}
    .style-head {{
      display: flex;
      align-items: center;
      gap: 0.5rem;
      margin-bottom: 0.75rem;
      font-size: 0.9rem;
    }}
    .track-pill {{
      font-size: 0.7rem;
      text-transform: uppercase;
      letter-spacing: 0.05em;
      padding: 0.15rem 0.45rem;
      border-radius: 999px;
      border: 1px solid var(--border);
      color: var(--muted);
    }}
    .badge.mock {{
      margin-left: auto;
      font-size: 0.7rem;
      padding: 0.1rem 0.4rem;
      border-radius: 4px;
      background: #8a6d3b33;
      color: var(--muted);
    }}
    .cand-row {{
      display: grid;
      grid-template-columns: repeat(2, 1fr);
      gap: 0.65rem;
    }}
    .cand {{
      appearance: none;
      border: 2px solid transparent;
      border-radius: 8px;
      padding: 0.25rem;
      background: transparent;
      cursor: pointer;
      text-align: center;
      color: var(--muted);
      transition: border-color 0.15s ease;
    }}
    .cand.selected {{
      border-color: var(--accent);
      color: var(--ink);
    }}
    .cand img {{
      width: 100%;
      aspect-ratio: 1 / 1;
      object-fit: cover;
      display: block;
      border-radius: 5px;
    }}
    .cand-label {{
      display: block;
      margin-top: 0.35rem;
      font-size: 0.78rem;
    }}
    .pick-bar {{
      position: fixed;
      left: 0; right: 0; bottom: 0;
      background: var(--card);
      border-top: 1px solid var(--border);
      padding: 0.85rem 2rem;
      display: flex;
      align-items: center;
      gap: 1rem;
    }}
    .pick-cmd {{
      flex: 1;
      font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
      font-size: 0.82rem;
      white-space: nowrap;
      overflow-x: auto;
      color: var(--ink);
    }}
    .copy-btn {{
      padding: 0.45rem 0.9rem;
      border-radius: 6px;
      border: 1px solid var(--border);
      background: var(--accent);
      color: #fff;
      cursor: pointer;
      font-size: 0.84rem;
    }}
  </style>
</head>
<body>
  <h1>10and30.xyz — Local Candidate Review</h1>
  <p class="sub">Private local sheet (gitignored). Click any candidate to mark it as the winner, then run the generated <code>--pick</code> command before packing.</p>
  {''.join(sections_html) if sections_html else '<p>No candidates generated yet.</p>'}
  <div class="pick-bar">
    <div id="pickCmd" class="pick-cmd">No changes yet (defaults to Candidate 1 for each tile).</div>
    <button class="copy-btn" type="button" onclick="copyCmd()">Copy command</button>
  </div>
  <script>
    const picks = {{}};
    function selectCand(btn) {{
      const key = btn.dataset.key;
      const idx = btn.dataset.idx;
      btn.parentElement.querySelectorAll('.cand').forEach(el => el.classList.remove('selected'));
      btn.classList.add('selected');
      picks[key] = idx;
      const args = Object.entries(picks).map(([k, v]) => `--pick ${{k}}=${{v}}`).join(' ');
      document.getElementById('pickCmd').textContent =
        args ? `.venv/bin/python pipeline/generate.py ${{args}}` : 'No changes yet.';
    }}
    function copyCmd() {{
      const text = document.getElementById('pickCmd').textContent;
      if (navigator.clipboard && text.startsWith('.venv')) {{
        navigator.clipboard.writeText(text);
      }}
    }}
  </script>
</body>
</html>
"""
    REVIEW_HTML_PATH.write_text(doc, encoding="utf-8")
    return REVIEW_HTML_PATH


def apply_picks(cache: Dict[str, Any], picks: List[str]) -> int:
    """Apply `--pick YYYY-MM:style_id=1` selections to build_cache.json."""
    updated = 0
    entries = cache.get("entries", {})
    for spec in picks:
        if "=" not in spec:
            raise ValueError(f"Invalid --pick format {spec!r}; expected YYYY-MM:style_id=N")
        key, val_str = spec.split("=", 1)
        idx = int(val_str) - 1
        if key not in entries:
            raise KeyError(f"Cache entry not found for {key!r}")
        cands = entries[key].get("candidates", [])
        if idx < 0 or idx >= len(cands):
            raise IndexError(f"Candidate index {idx + 1} out of range for {key} (1..{len(cands)})")
        entries[key]["selected_index"] = idx
        updated += 1
        print(f"[picked]    {key} -> candidate {idx + 1}")
    return updated


def generate_for_briefs(
    months: List[str],
    config: dict,
    track: Optional[str] = None,
    style: Optional[str] = None,
    candidates_count: Optional[int] = None,
    force: bool = False,
    mock: bool = False,
) -> Tuple[int, int]:
    """Generate candidate images for the given months & filtered styles."""
    styles = load_styles(track_filter=track, style_filter=style)
    all_styles = load_styles()
    cache = load_build_cache()
    entries = cache["entries"]

    num_candidates = candidates_count or int(config.get("models", {}).get("candidates_per_style", 2))
    model_version = "mock-procedural-v1" if mock else resolve_image_model(config)

    generated_count = 0
    skipped_count = 0

    for month in months:
        brief = load_cached_brief(month)
        if not brief:
            print(f"[skip]      {month} (no cached brief; run distill.py first)")
            continue
        bhash = compute_brief_hash(brief)
        shash = brief.get("source_hash", "")

        for st in styles:
            sid = st["id"]
            key = f"{month}:{sid}"
            existing = entries.get(key)

            cache_valid = (
                not force
                and existing is not None
                and existing.get("source_hash") == shash
                and existing.get("brief_hash") == bhash
                and existing.get("style_hash") == st["style_hash"]
                and existing.get("model_version") == model_version
                and len(existing.get("candidates", [])) >= num_candidates
                and all((REPO_ROOT / p).exists() for p in existing.get("candidates", []))
            )

            if cache_valid:
                skipped_count += 1
                print(f"[cached]    {month} / {sid:<16} (hashes unchanged)")
                continue

            out_dir = CANDIDATES_DIR / month
            out_dir.mkdir(parents=True, exist_ok=True)
            cand_rel_paths: List[str] = []

            for c_idx in range(num_candidates):
                prompt = compose_prompt(brief, st, candidate_idx=c_idx)
                if mock:
                    img = _generate_mock_image(brief, st, candidate_idx=c_idx)
                else:
                    img = _generate_live_image(prompt, model=model_version)

                out_file = out_dir / f"{sid}_c{c_idx + 1}.png"
                img.save(out_file, format="PNG")
                cand_rel_paths.append(str(out_file.relative_to(REPO_ROOT)))

            entries[key] = {
                "month": month,
                "style_id": sid,
                "track": st["track"],
                "source_hash": shash,
                "brief_hash": bhash,
                "style_hash": st["style_hash"],
                "model_version": model_version,
                "candidates": cand_rel_paths,
                "selected_index": 0,
                "mock": mock,
            }
            save_build_cache(cache)
            generated_count += 1
            mode_tag = "mock" if mock else model_version
            print(f"[generated] {month} / {sid:<16} ({num_candidates} candidates via {mode_tag})")

    generate_review_html(cache, all_styles)
    return generated_count, skipped_count


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        description="Stage 2-3: Generate 1:1 candidate artworks & local review.html."
    )
    parser.add_argument(
        "--config",
        type=Path,
        default=REPO_ROOT / "config.yaml",
        help="Path to config.yaml.",
    )
    parser.add_argument("--month", help="Generate only for a single month (YYYY-MM).")
    parser.add_argument(
        "--track",
        choices=["abstract", "narrative", "chronicle"],
        help="Filter styles by track.",
    )
    parser.add_argument("--style", help="Filter to a single style ID (e.g. risograph).")
    parser.add_argument("--candidates", type=int, help="Candidates per (month, style).")
    parser.add_argument("--force", action="store_true", help="Ignore cache and regenerate.")
    parser.add_argument(
        "--mock",
        action="store_true",
        help="Generate deterministic procedural preview images (zero API calls).",
    )
    parser.add_argument(
        "--pick",
        action="append",
        default=[],
        help="Select winning candidate: YYYY-MM:style_id=1 (1-indexed). Repeatable.",
    )
    parser.add_argument(
        "--review-only",
        action="store_true",
        help="Only rebuild review.html from current cache.",
    )
    args = parser.parse_args(argv)

    config = load_config(args.config)
    all_styles = load_styles()

    if args.pick:
        cache = load_build_cache()
        apply_picks(cache, args.pick)
        save_build_cache(cache)
        generate_review_html(cache, all_styles)
        print(f"Updated {REVIEW_HTML_PATH.name}.")
        return 0

    if args.review_only:
        cache = load_build_cache()
        generate_review_html(cache, all_styles)
        print(f"Rebuilt {REVIEW_HTML_PATH.name}.")
        return 0

    if args.month:
        months = [args.month]
    else:
        months = sorted(p.stem for p in BRIEFS_DIR.glob("*.json")) if BRIEFS_DIR.exists() else []

    if not months:
        print("No cached briefs found in .cache/briefs/. Run pipeline/distill.py first.")
        return 0

    gen_n, skip_n = generate_for_briefs(
        months=months,
        config=config,
        track=args.track,
        style=args.style,
        candidates_count=args.candidates,
        force=args.force,
        mock=args.mock,
    )
    print(f"\nStage 2-3 complete: {gen_n} generated, {skip_n} cached. Review sheet: {REVIEW_HTML_PATH.name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
