#!/usr/bin/env python3
"""
Stage 1: Private Dual-Track Distillation for 10and30.xyz.

Distills one month's extracted notes into a unified, style-agnostic brief.json
saved strictly in `.cache/briefs/YYYY-MM.json` (gitignored).

Produces both:
  - `mood` (non-representational, zero concrete objects, numeric 0..1 vectors)
  - `scene` (anonymized symbolic single setting with 2-3 woven motifs, zero text)
anchored to the same `shared` emotional_arc and palette.

PRIVACY INVARIANT: Never prints raw note text to stdout, stderr, or logs.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

from dotenv import load_dotenv
from google import genai
from google.genai import types

# Allow running both as `python pipeline/distill.py` and as a module import
if str(Path(__file__).resolve().parent.parent) not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from pipeline.extract import (
    REPO_ROOT,
    MonthNotes,
    extract_all_months,
    load_config,
    resolve_source_dir,
)

CACHE_DIR = REPO_ROOT / ".cache"
BRIEFS_DIR = CACHE_DIR / "briefs"
BRIEF_SCHEMA_VERSION = 2

SYSTEM_PROMPT = """You are an artistic director distilling a person's private monthly journal highlights into an anonymized, poetic visual brief for a 1:1 square fine-art tile.

STRICT PRIVACY & ARTISTIC RULES:
1. Strip ALL personal proper nouns, real names, company/product names, street addresses, and specific identifiable faces from every field. Translate personal relationships into warm generic roles (e.g. "his wife", "a close friend", "a couple") rather than using names or nicknames.
2. `shared`: Establish one cohesive `emotional_arc` (1 sentence), 3-5 `mood_keywords`, and a 4-color evocative `palette` (e.g. "deep slate indigo", "muted amber glow", "cool winter mist", "raw linen").
3. `mood` (for Abstract styles):
   - MUST contain ZERO concrete objects, places, people, or literal events. Purely emotional, chromatic, atmospheric, and textural.
   - `vectors`: five floats strictly between 0.0 and 1.0: `valence` (0=melancholic/heavy, 1=joyful/uplifting), `energy` (0=still/quiet, 1=kinetic/intense), `warmth` (0=cool/crisp, 1=warm/cozy), `density` (0=sparse/minimal, 1=layered/rich), `tension` (0=serene/resolved, 1=charged/restless).
   - `movement`: 1 short phrase describing abstract visual flow or drift.
   - `texture_feel`: 1 short phrase describing tactile surface quality.
4. `scene` (for Symbolic Illustrative styles):
   - Unify the month into ONE single serene, symbolic `hero_setting` (never a cluttered collage or split panels).
   - `symbolic_motifs`: 2 to 3 anonymous symbolic objects or natural elements woven naturally into that single setting.
   - ZERO readable text, letters, numbers, logos, signs, or identifiable faces.
   - `lighting`: 1 short phrase describing light quality and contrast.
   - `composition_focus`: 1 short phrase describing framing and depth.
5. `chronicle` (for Detailed Life-Chronicle Illustrative styles):
   - Reflect ALL concrete details mentioned in the raw notes — specifically `people` (by relationship/role, e.g. "the author and his wife"), `activities` (what they did), `objects_and_places` (every distinct food, item, landmark, room, or nature spot mentioned), unified into one rich, cohesive lived-in `setting` and `composition`.
   - Still keep ZERO readable text, zero real names, and zero photorealistic faces.

Return ONLY valid JSON matching the exact schema:
{
  "shared": {
    "emotional_arc": "string",
    "mood_keywords": ["string", "..."],
    "palette": ["string", "string", "string", "string"]
  },
  "mood": {
    "vectors": {
      "valence": 0.0,
      "energy": 0.0,
      "warmth": 0.0,
      "density": 0.0,
      "tension": 0.0
    },
    "movement": "string",
    "texture_feel": "string"
  },
  "scene": {
    "hero_setting": "string",
    "symbolic_motifs": ["string", "string"],
    "lighting": "string",
    "composition_focus": "string"
  },
  "chronicle": {
    "setting": "string",
    "people": ["string", "..."],
    "activities": ["string", "..."],
    "objects_and_places": ["string", "..."],
    "composition": "string"
  }
}
"""


def compute_brief_hash(brief: Dict[str, Any]) -> str:
    """Compute canonical SHA-256 hash of a brief dictionary."""
    canonical = json.dumps(brief, sort_keys=True, ensure_ascii=False).encode("utf-8")
    return f"sha256:{hashlib.sha256(canonical).hexdigest()}"


def brief_path(month: str) -> Path:
    return BRIEFS_DIR / f"{month}.json"


def load_cached_brief(month: str) -> Optional[Dict[str, Any]]:
    path = brief_path(month)
    if not path.exists():
        return None
    try:
        with path.open("r", encoding="utf-8") as f:
            return json.load(f)
    except (OSError, json.JSONDecodeError):
        return None


def _clamp01(val: Any, default: float = 0.5) -> float:
    try:
        f = float(val)
    except (TypeError, ValueError):
        return default
    return round(max(0.0, min(1.0, f)), 3)


def _load_private_aliases() -> str:
    """Load optional private alias hints from .env (never committed or printed)."""
    load_dotenv(REPO_ROOT / ".env")
    raw = os.environ.get("DISTILL_ALIASES", "").strip()
    if not raw:
        return ""
    lines = []
    for pair in raw.split(";"):
        if "=" in pair:
            k, v = pair.split("=", 1)
            k, v = k.strip(), v.strip()
            if k and v:
                lines.append(f"- '{k}' refers to {v} (render visually as that relationship role, never write the name/nickname as text).")
    if not lines:
        return ""
    return "\nPRIVATE AUTHOR CONTEXT (use to understand relationships, never output names/nicknames):\n" + "\n".join(lines) + "\n"


def _brief_is_current(cached: Optional[Dict[str, Any]], source_hash: str) -> bool:
    return (
        cached is not None
        and cached.get("source_hash") == source_hash
        and int(cached.get("schema_version", 1)) >= BRIEF_SCHEMA_VERSION
        and isinstance(cached.get("chronicle"), dict)
    )


def _validate_brief(raw: Dict[str, Any], month: str, source_hash: str) -> Dict[str, Any]:
    shared = raw.get("shared") or {}
    mood = raw.get("mood") or {}
    vectors = mood.get("vectors") or {}
    scene = raw.get("scene") or {}
    chronicle = raw.get("chronicle") or {}

    palette = [str(c).strip() for c in (shared.get("palette") or []) if str(c).strip()][:5]
    if len(palette) < 3:
        palette = ["deep slate indigo", "cool winter mist", "muted amber glow", "raw linen"]

    keywords = [str(k).strip() for k in (shared.get("mood_keywords") or []) if str(k).strip()][:6]
    if not keywords:
        keywords = ["stillness", "reflection", "clarity"]

    motifs = [str(m).strip() for m in (scene.get("symbolic_motifs") or []) if str(m).strip()][:3]
    if len(motifs) < 2:
        motifs = motifs + ["a warm lantern glow", "a quiet horizon of trees"][len(motifs) :]

    people = [str(p).strip() for p in (chronicle.get("people") or []) if str(p).strip()][:8]
    activities = [str(a).strip() for a in (chronicle.get("activities") or []) if str(a).strip()][:10]
    objects_places = [str(o).strip() for o in (chronicle.get("objects_and_places") or []) if str(o).strip()][:12]

    return {
        "schema_version": BRIEF_SCHEMA_VERSION,
        "month": month,
        "source_hash": source_hash,
        "shared": {
            "emotional_arc": str(shared.get("emotional_arc", "")).strip()
            or "Quiet transition from focused effort into calm clarity",
            "mood_keywords": keywords,
            "palette": palette,
        },
        "mood": {
            "vectors": {
                "valence": _clamp01(vectors.get("valence"), 0.55),
                "energy": _clamp01(vectors.get("energy"), 0.45),
                "warmth": _clamp01(vectors.get("warmth"), 0.55),
                "density": _clamp01(vectors.get("density"), 0.40),
                "tension": _clamp01(vectors.get("tension"), 0.30),
            },
            "movement": str(mood.get("movement", "")).strip()
            or "slow horizontal drift with soft atmospheric diffusion",
            "texture_feel": str(mood.get("texture_feel", "")).strip()
            or "quiet matte grain with subtle luminosity",
        },
        "scene": {
            "hero_setting": str(scene.get("hero_setting", "")).strip()
            or "A quiet wooden window sill looking out toward distant hills at dusk",
            "symbolic_motifs": motifs,
            "lighting": str(scene.get("lighting", "")).strip()
            or "soft twilight glow balanced with warm interior light",
            "composition_focus": str(scene.get("composition_focus", "")).strip()
            or "calm foreground elements framing an expansive atmospheric background",
        },
        "chronicle": {
            "setting": str(chronicle.get("setting", "")).strip()
            or str(scene.get("hero_setting", "")).strip()
            or "A warm everyday neighborhood and home scene weaving the month's moments together",
            "people": people or ["the author in a quiet candid moment"],
            "activities": activities or ["everyday quiet routines and walks"],
            "objects_and_places": objects_places or motifs,
            "composition": str(chronicle.get("composition", "")).strip()
            or "rich continuous storybook tableau linking foreground, midground, and background moments",
        },
    }


def _get_genai_client() -> genai.Client:
    load_dotenv(REPO_ROOT / ".env")
    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not api_key:
        raise ValueError("GEMINI_API_KEY is not set in .env.")
    return genai.Client(api_key=api_key)


def resolve_llm_model(config: dict) -> str:
    load_dotenv(REPO_ROOT / ".env")
    return (
        os.environ.get("LLM_MODEL", "").strip()
        or config.get("models", {}).get("llm_model", "gemini-3.5-flash-lite")
    )


def distill_month(
    notes: MonthNotes,
    config: dict,
    client: Optional[genai.Client] = None,
    force: bool = False,
) -> tuple[Dict[str, Any], bool]:
    """Distill a single month into `.cache/briefs/YYYY-MM.json`.

    Returns `(brief_dict, was_regenerated)`.
    """
    cached = load_cached_brief(notes.month)
    if not force and _brief_is_current(cached, notes.source_hash):
        return cached, False

    if client is None:
        client = _get_genai_client()

    model = resolve_llm_model(config)
    system_instruction = SYSTEM_PROMPT + _load_private_aliases()
    bullet_block = "\n".join(f"- {item}" for item in notes.items)
    user_prompt = (
        f"Month: {notes.month}\n"
        f"Private highlights ({notes.item_count} items):\n"
        f"{bullet_block}\n\n"
        "Distill these into the anonymized JSON brief following all privacy and artistic rules."
    )

    response = client.models.generate_content(
        model=model,
        contents=user_prompt,
        config=types.GenerateContentConfig(
            system_instruction=system_instruction,
            response_mime_type="application/json",
            temperature=0.7,
        ),
    )

    raw_text = (response.text or "").strip()
    # Strip markdown code fences if present
    if raw_text.startswith("```"):
        lines = raw_text.splitlines()
        raw_text = "\n".join(lines[1:-1] if lines[-1].strip() == "```" else lines[1:]).strip()

    parsed = json.loads(raw_text)
    brief = _validate_brief(parsed, month=notes.month, source_hash=notes.source_hash)

    BRIEFS_DIR.mkdir(parents=True, exist_ok=True)
    with brief_path(notes.month).open("w", encoding="utf-8") as f:
        json.dump(brief, f, indent=2, ensure_ascii=False)
        f.write("\n")

    return brief, True


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        description="Stage 1: Distill private monthly notes into cached dual-track brief.json."
    )
    parser.add_argument("--source", help="Override NOTES_SOURCE_DIR from .env.")
    parser.add_argument(
        "--config",
        type=Path,
        default=REPO_ROOT / "config.yaml",
        help="Path to config.yaml.",
    )
    parser.add_argument("--month", help="Distill only a single month (YYYY-MM).")
    parser.add_argument(
        "--force",
        action="store_true",
        help="Re-distill even if cached brief source_hash matches.",
    )
    args = parser.parse_args(argv)

    config = load_config(args.config)
    source_dir = resolve_source_dir(args.source)
    months = extract_all_months(source_dir, config, only_month=args.month)

    if not months:
        print("No eligible months found.")
        return 0

    client: Optional[genai.Client] = None
    regenerated = 0
    cached_hits = 0

    for month, notes in months.items():
        cached = load_cached_brief(month)
        if not args.force and _brief_is_current(cached, notes.source_hash):
            cached_hits += 1
            print(f"[cached]    {month}  ({notes.item_count} notes, hash unchanged)")
            continue

        if client is None:
            client = _get_genai_client()

        brief, _ = distill_month(notes, config=config, client=client, force=args.force)
        regenerated += 1
        bhash = compute_brief_hash(brief)[:19]
        palette_str = ", ".join(brief["shared"]["palette"][:4])
        print(f"[distilled] {month}  ({notes.item_count} notes -> {bhash} | palette: {palette_str})")

    print(f"\nStage 1 complete: {regenerated} distilled, {cached_hits} cached.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
