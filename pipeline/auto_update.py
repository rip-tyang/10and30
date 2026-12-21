#!/usr/bin/env python3
"""
Daily unattended auto-updater for 10and30.xyz (runs locally on macOS via launchd).

Logic:
  1. Targets the PREVIOUS calendar month (e.g., in Dec 2026 -> targets 2026-11).
  2. If all active styles are already live-compiled & packed for that month -> skip (exit 0).
  3. If raw notes for that month are missing or empty -> skip (exit 0).
  4. Otherwise: distill -> generate (1 candidate/style by default) -> pack -> privacy audit
     -> commit & push `dist/` only -> send macOS success notification.
  5. On any LLM, billing/quota, auth, audit, or git failure -> send macOS Notification Center
     alert and log a sanitized entry to `.cache/auto_update.log`.

PRIVACY INVARIANT: Never logs, prints, or includes raw note text in notifications.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import subprocess
import sys
from pathlib import Path
from typing import List, Optional

if str(Path(__file__).resolve().parent.parent) not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from pipeline.distill import CACHE_DIR, distill_month
from pipeline.extract import REPO_ROOT, extract_all_months, load_config, resolve_source_dir
from pipeline.generate import generate_for_briefs, load_build_cache, load_styles
from pipeline.pack import DIST_DIR, audit_dist, pack_all

LOG_PATH = CACHE_DIR / "auto_update.log"


def get_previous_month(today: Optional[dt.date] = None) -> str:
    """Return YYYY-MM for the previous calendar month."""
    d = today or dt.date.today()
    first_of_this_month = d.replace(day=1)
    last_of_prev = first_of_this_month - dt.timedelta(days=1)
    return f"{last_of_prev.year:04d}-{last_of_prev.month:02d}"


def log_event(message: str) -> None:
    """Append a sanitized timestamped line to `.cache/auto_update.log` and stdout."""
    ts = dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    line = f"[{ts}] {message}"
    print(line, flush=True)
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    with LOG_PATH.open("a", encoding="utf-8") as f:
        f.write(line + "\n")


def notify_macos(title: str, subtitle: str, message: str, is_error: bool = False) -> None:
    """Send a native macOS Notification Center banner via osascript."""
    def _esc(s: str) -> str:
        return s.replace("\\", "\\\\").replace('"', '\\"').replace("\n", " ")[:220]

    sound_clause = ' sound name "Basso"' if is_error else ""
    script = (
        f'display notification "{_esc(message)}" '
        f'with title "{_esc(title)}" '
        f'subtitle "{_esc(subtitle)}"{sound_clause}'
    )
    try:
        subprocess.run(
            ["osascript", "-e", script],
            check=False,
            capture_output=True,
            timeout=10,
        )
    except Exception:
        # Never crash the runner if notification service is unavailable
        pass


def classify_error(exc: Exception) -> tuple[str, str]:
    """Return (short_subtitle, sanitized_summary) for an exception."""
    raw = f"{type(exc).__name__}: {exc}"
    low = raw.lower()
    if any(k in low for k in ("429", "resource_exhausted", "quota", "billing", "insufficient")):
        return (
            "LLM Quota / Billing Error",
            "Gemini API quota exhausted or billing issue. Check Google AI Studio balance.",
        )
    if any(k in low for k in ("401", "403", "api_key", "permission_denied", "unauthenticated")):
        return (
            "LLM Auth Error",
            "Gemini API authentication failed. Verify GEMINI_API_KEY in .env.",
        )
    if any(k in low for k in ("timeout", "connection", "network", "dns", "urlopen")):
        return (
            "Network Error",
            "Could not reach Gemini API or GitHub. Will retry on next daily run.",
        )
    return (
        f"Compile Error ({type(exc).__name__})",
        str(exc).splitlines()[0][:180] or "Check .cache/auto_update.log for details.",
    )


def is_month_already_compiled(month: str) -> bool:
    """Return True iff every active style is live-compiled (non-mock) and in dist/manifest.json."""
    active_ids = [s["id"] for s in load_styles()]
    if not active_ids:
        return False

    cache = load_build_cache().get("entries", {})
    for sid in active_ids:
        entry = cache.get(f"{month}:{sid}")
        if not entry or entry.get("mock", False):
            return False

    manifest_path = DIST_DIR / "manifest.json"
    if not manifest_path.exists():
        return False
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return False

    m_entry = (manifest.get("months") or {}).get(month)
    if not m_entry:
        return False
    packed_styles = set(m_entry.get("styles") or [])
    return all(sid in packed_styles for sid in active_ids)


def git_commit_and_push_dist(month: str) -> bool:
    """Stage ONLY dist/, commit if changed, and push to origin HEAD."""
    subprocess.run(
        ["git", "add", "dist/"],
        cwd=REPO_ROOT,
        check=True,
        capture_output=True,
        text=True,
    )
    diff = subprocess.run(
        ["git", "diff", "--cached", "--quiet"],
        cwd=REPO_ROOT,
        check=False,
    )
    if diff.returncode == 0:
        return False

    subprocess.run(
        ["git", "commit", "-m", f"Auto-compile {month} tiles"],
        cwd=REPO_ROOT,
        check=True,
        capture_output=True,
        text=True,
    )
    subprocess.run(
        ["git", "push", "origin", "HEAD"],
        cwd=REPO_ROOT,
        check=True,
        capture_output=True,
        text=True,
    )
    return True


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        description="Daily previous-month auto-updater for 10and30.xyz with macOS notifications."
    )
    parser.add_argument("--month", help="Override target month (default: previous calendar month).")
    parser.add_argument("--candidates", type=int, default=1, help="Candidates per style (default: 1).")
    parser.add_argument("--dry-run", action="store_true", help="Check status only; do not call APIs or push.")
    parser.add_argument("--no-push", action="store_true", help="Compile & pack locally without git commit/push.")
    parser.add_argument("--test-notify", action="store_true", help="Send a test macOS notification and exit.")
    args = parser.parse_args(argv)

    if args.test_notify:
        notify_macos(
            "10and30.xyz",
            "Notification Check",
            "Daily auto-updater notifications are working.",
            is_error=False,
        )
        print("Sent test macOS notification.")
        return 0

    target_month = args.month or get_previous_month()

    try:
        config = load_config()

        # 1. Skip if already live-compiled for all active styles
        if is_month_already_compiled(target_month):
            log_event(f"[skip] {target_month}: already live-compiled for all active styles.")
            return 0

        # 2. Check if raw notes exist for target_month
        source_dir = resolve_source_dir()
        months_map = extract_all_months(source_dir, config, only_month=target_month)
        if target_month not in months_map:
            log_event(f"[skip] {target_month}: raw notes not available yet.")
            return 0

        notes = months_map[target_month]
        if args.dry_run:
            log_event(
                f"[dry-run] {target_month}: ready to compile "
                f"({notes.item_count} note items, hash={notes.source_hash[:19]})."
            )
            return 0

        # 3. Distill -> Generate -> Pack -> Audit
        log_event(f"[start] {target_month}: compiling ({notes.item_count} notes)...")
        distill_month(notes, config=config, force=False)
        generate_for_briefs(
            months=[target_month],
            config=config,
            candidates_count=args.candidates,
            force=False,
            mock=False,
        )
        pack_all(config=config)
        if not audit_dist(config=config):
            log_event(f"[error] {target_month}: privacy/metadata audit failed; aborted push.")
            notify_macos(
                "10and30.xyz",
                "Privacy Audit Failed",
                f"{target_month} failed the privacy/metadata audit. Nothing was pushed.",
                is_error=True,
            )
            return 1

        # 4. Commit & push dist/ only
        pushed = False
        if not args.no_push:
            pushed = git_commit_and_push_dist(target_month)

        status_msg = (
            f"Compiled & pushed {target_month} to GitHub Pages."
            if pushed
            else f"Compiled & packed {target_month} locally."
        )
        log_event(f"[done] {target_month}: {status_msg}")
        notify_macos("10and30.xyz", f"{target_month} Published", status_msg, is_error=False)
        return 0

    except Exception as exc:
        subtitle, summary = classify_error(exc)
        log_event(f"[error] {target_month}: {subtitle} — {summary}")
        notify_macos("10and30.xyz", subtitle, f"{target_month}: {summary}", is_error=True)
        return 1


if __name__ == "__main__":
    sys.exit(main())
