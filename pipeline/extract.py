#!/usr/bin/env python3
"""
Stage 0 / Phase 1: Read-only notes extractor for 10and30.xyz.

Reads the designated subset of an external private notes repository (never copied
into this repo), parses YYYY-MM entries (1 to max_items), and computes canonical
SHA-256 source_hash values.

PRIVACY INVARIANT: This module NEVER prints raw note text to stdout, stderr, or logs.
"""

from __future__ import annotations

import argparse
import hashlib
import os
import re
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional

import yaml
from dotenv import load_dotenv

REPO_ROOT = Path(__file__).resolve().parent.parent
MONTH_FILENAME_RE = re.compile(r"^(\d{4}-\d{2})\.md$")
LIST_MARKER_RE = re.compile(r"^(?:[-*+]\s+|\d+[.)]\s+|-\s+\[[ xX]\]\s+)")
SKIP_DIRS = {".git", ".obsidian", ".trash", "node_modules", "__pycache__"}


@dataclass(frozen=True)
class MonthNotes:
    """In-memory representation of one month's extracted notes.

    Never serialize `items` to public files or print them to logs/stdout.
    """

    month: str
    items: tuple[str, ...]
    source_hash: str
    truncated: bool = False

    @property
    def item_count(self) -> int:
        return len(self.items)

    def __repr__(self) -> str:
        # Redact note contents even in repr/debug traces.
        return (
            f"MonthNotes(month={self.month!r}, item_count={self.item_count}, "
            f"source_hash={self.source_hash!r}, truncated={self.truncated})"
        )


def load_config(config_path: Optional[Path] = None) -> dict:
    """Load public-safe config.yaml."""
    path = Path(config_path) if config_path else REPO_ROOT / "config.yaml"
    if not path.exists():
        raise FileNotFoundError(f"Config file not found: {path}")
    with path.open("r", encoding="utf-8") as f:
        return yaml.safe_load(f) or {}


def resolve_source_dir(cli_source: Optional[str] = None) -> Path:
    """Resolve the external private notes directory from CLI flag or .env."""
    load_dotenv(REPO_ROOT / ".env")
    raw = cli_source or os.environ.get("NOTES_SOURCE_DIR", "").strip()
    if not raw:
        raise ValueError(
            "Notes source directory not configured. Set NOTES_SOURCE_DIR in .env "
            "or pass --source /path/to/notes."
        )
    source_dir = Path(raw).expanduser().resolve()
    if not source_dir.exists() or not source_dir.is_dir():
        raise FileNotFoundError(f"Notes source directory does not exist: {source_dir}")
    # Guardrail: ensure notes source is NOT inside this repository.
    try:
        source_dir.relative_to(REPO_ROOT.resolve())
    except ValueError:
        pass
    else:
        raise ValueError(
            "Privacy guardrail triggered: NOTES_SOURCE_DIR must live outside "
            "the 10and30 repository."
        )
    return source_dir


def _extract_heading_section(text: str, heading: str, level: int = 2) -> Optional[str]:
    """Return the body under the first matching Markdown heading, or None."""
    hashes = "#" * level
    # Allow flexible internal whitespace in heading title (e.g. "10 and 30").
    escaped_words = r"\s+".join(re.escape(w) for w in heading.strip().split())
    pattern = re.compile(rf"(?im)^{hashes}\s+{escaped_words}\s*$")
    match = pattern.search(text)
    if not match:
        return None
    rest = text[match.end() :]
    # Stop at the next heading of the same or higher level.
    next_heading = re.search(rf"(?m)^#{{1,{level}}}\s+", rest)
    return rest[: next_heading.start()] if next_heading else rest


def _has_frontmatter_flag(text: str, key: str) -> bool:
    """Check if YAML frontmatter contains `key: true`."""
    if not text.startswith("---"):
        return False
    end = re.search(r"(?m)^---\s*$", text[3:])
    if not end:
        return False
    fm_block = text[3 : 3 + end.start()]
    try:
        data = yaml.safe_load(fm_block)
    except yaml.YAMLError:
        return False
    return isinstance(data, dict) and bool(data.get(key))


def _strip_frontmatter(text: str) -> str:
    if not text.startswith("---"):
        return text
    end = re.search(r"(?m)^---\s*$", text[3:])
    if not end:
        return text
    return text[3 + end.end() :]


def _parse_items(section_text: str, max_items: int = 10) -> tuple[list[str], bool]:
    """Parse 1..max_items clean note entries from a Markdown section."""
    items: list[str] = []
    for raw_line in section_text.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        # Skip horizontal rules or HTML comments
        if line in {"---", "***", "___"} or (line.startswith("<!--") and line.endswith("-->")):
            continue
        # Strip leading list markers (- , * , 1. , - [ ] )
        cleaned = LIST_MARKER_RE.sub("", line).strip()
        if cleaned:
            items.append(cleaned)

    truncated = len(items) > max_items
    if truncated:
        items = items[:max_items]
    return items, truncated


def compute_source_hash(items: list[str] | tuple[str, ...]) -> str:
    """Compute canonical SHA-256 hash over normalized note items."""
    normalized = "\n".join(item.strip() for item in items).encode("utf-8")
    digest = hashlib.sha256(normalized).hexdigest()
    return f"sha256:{digest}"


def extract_month_file(
    file_path: Path,
    month: str,
    extraction_cfg: dict,
) -> Optional[MonthNotes]:
    """Extract notes for a single YYYY-MM Markdown file according to config."""
    mode = extraction_cfg.get("mode", "heading")
    max_items = int(extraction_cfg.get("max_items", 10))

    text = file_path.read_text(encoding="utf-8", errors="replace")

    if mode == "heading":
        heading = extraction_cfg.get("heading", "10 and 30")
        level = int(extraction_cfg.get("heading_level", 2))
        section = _extract_heading_section(text, heading=heading, level=level)
        if section is None:
            return None
    elif mode == "frontmatter":
        fm_key = extraction_cfg.get("frontmatter_key", "10and30")
        if not _has_frontmatter_flag(text, fm_key):
            return None
        section = _strip_frontmatter(text)
    elif mode == "folder":
        section = _strip_frontmatter(text)
    else:
        raise ValueError(f"Unsupported extraction mode: {mode!r}")

    items, truncated = _parse_items(section, max_items=max_items)
    if not items:
        return None

    return MonthNotes(
        month=month,
        items=tuple(items),
        source_hash=compute_source_hash(items),
        truncated=truncated,
    )


def extract_all_months(
    source_dir: Path,
    config: dict,
    only_month: Optional[str] = None,
) -> Dict[str, MonthNotes]:
    """Discover and extract all eligible YYYY-MM notes under source_dir."""
    extraction_cfg = config.get("extraction", {})
    results: Dict[str, MonthNotes] = {}

    for dirpath, dirnames, filenames in os.walk(source_dir):
        dirnames[:] = sorted(d for d in dirnames if d not in SKIP_DIRS and not d.startswith("."))
        for filename in sorted(filenames):
            match = MONTH_FILENAME_RE.match(filename)
            if not match:
                continue
            month = match.group(1)
            if only_month and month != only_month:
                continue
            file_path = Path(dirpath) / filename
            extracted = extract_month_file(file_path, month=month, extraction_cfg=extraction_cfg)
            if extracted is not None:
                results[month] = extracted

    return dict(sorted(results.items()))


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        description="Read-only notes extractor for 10and30.xyz (never prints raw note text)."
    )
    parser.add_argument(
        "--source",
        help="Override NOTES_SOURCE_DIR from .env (external private notes path).",
    )
    parser.add_argument(
        "--config",
        type=Path,
        default=REPO_ROOT / "config.yaml",
        help="Path to config.yaml.",
    )
    parser.add_argument(
        "--month",
        help="Extract only a single month (YYYY-MM).",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Print discovered months, item counts, and SHA-256 hashes (zero raw text).",
    )
    args = parser.parse_args(argv)

    config = load_config(args.config)
    source_dir = resolve_source_dir(args.source)
    months = extract_all_months(source_dir, config, only_month=args.month)

    start_month = config.get("grid", {}).get("start_month")
    print(f"Extraction mode : {config.get('extraction', {}).get('mode', 'heading')}")
    print(f"Heading target  : ## {config.get('extraction', {}).get('heading', '10 and 30')}")
    print(f"Anchor month    : {start_month}")
    print(f"Months found    : {len(months)}")

    if not months:
        print("No eligible months found.")
        return 0

    earliest = next(iter(months))
    latest = next(reversed(months))
    print(f"Date range      : {earliest} .. {latest}")
    print("-" * 72)
    print(f"{'MONTH':<10} {'ITEMS':>5}  {'SOURCE_HASH'}")
    print("-" * 72)
    for month, data in months.items():
        trunc_flag = " (capped)" if data.truncated else ""
        print(f"{month:<10} {data.item_count:>5}  {data.source_hash}{trunc_flag}")

    if args.dry_run:
        print("-" * 72)
        print("Dry run complete. Raw note text was never printed or written.")

    return 0


if __name__ == "__main__":
    sys.exit(main())
