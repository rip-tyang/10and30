#!/usr/bin/env python3
"""
CLI Orchestrator for 10and30.xyz (Stages 0 -> 4).

Runs:
  1. extract.py  (read-only parse of external private notes)
  2. distill.py  (Stage 1: private dual-track brief.json in .cache/briefs/)
  3. generate.py (Stage 2-3: style-locked candidates + review.html)
  4. pack.py     (Stage 4: metadata strip, crop, WebP tiles, sprites, manifest.json)
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import List, Optional

if str(Path(__file__).resolve().parent.parent) not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from pipeline.distill import distill_month
from pipeline.extract import REPO_ROOT, extract_all_months, load_config, resolve_source_dir
from pipeline.generate import generate_for_briefs


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="10and30.xyz full artwork compilation pipeline.")
    parser.add_argument("--source", help="Override NOTES_SOURCE_DIR from .env.")
    parser.add_argument("--config", type=Path, default=REPO_ROOT / "config.yaml")
    parser.add_argument("--month", help="Compile only a single month (YYYY-MM).")
    parser.add_argument("--track", choices=["abstract", "narrative", "chronicle"], help="Filter by track.")
    parser.add_argument("--style", help="Filter by style ID.")
    parser.add_argument("--candidates", type=int, help="Candidates per (month, style).")
    parser.add_argument("--force", action="store_true", help="Force regeneration ignoring cache.")
    parser.add_argument("--mock", action="store_true", help="Use procedural mock images for Stage 2.")
    parser.add_argument("--skip-pack", action="store_true", help="Stop after Stage 2-3 (before pack.py).")
    args = parser.parse_args(argv)

    config = load_config(args.config)
    source_dir = resolve_source_dir(args.source)
    months_map = extract_all_months(source_dir, config, only_month=args.month)

    if not months_map:
        print("No eligible months found.")
        return 0

    print(f"=== Stage 1: Distillation ({len(months_map)} month(s)) ===")
    for month, notes in months_map.items():
        brief, regen = distill_month(notes, config=config, force=args.force)
        tag = "distilled" if regen else "cached"
        print(f"[{tag:<9}] {month} ({notes.item_count} notes)")

    print(f"\n=== Stage 2-3: Generation ===")
    generate_for_briefs(
        months=list(months_map.keys()),
        config=config,
        track=args.track,
        style=args.style,
        candidates_count=args.candidates,
        force=args.force,
        mock=args.mock,
    )

    if not args.skip_pack:
        from pipeline.pack import audit_dist, pack_all

        print("\n=== Stage 4: Packing & Privacy Audit ===")
        pack_all(config=config)
        if not audit_dist(config=config, source_override=args.source):
            return 1

    return 0


if __name__ == "__main__":
    sys.exit(main())
