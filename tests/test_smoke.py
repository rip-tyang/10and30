"""Exercise the private-to-public boundary with synthetic input and committed assets."""

import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import urlsplit

from pipeline.extract import extract_all_months, load_config
from pipeline.pack import DIST_DIR, audit_dist

SYNTHETIC_NOTE = "A fictional scene used for the offline smoke test."


class ArchiveSmokeTest(unittest.TestCase):
    def setUp(self) -> None:
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.notes = Path(temp.name)
        (self.notes / "2023-01.md").write_text(
            f"## Other notes\n- Outside the selection.\n\n## 10 and 30\n- {SYNTHETIC_NOTE}\n",
            encoding="utf-8",
        )

    def test_extraction_and_privacy_audit(self) -> None:
        config = load_config()
        months = extract_all_months(self.notes, config)
        self.assertEqual(months["2023-01"].items, (SYNTHETIC_NOTE,))
        self.assertTrue(audit_dist(config=config, source_override=str(self.notes)))

    def test_manifest_assets_exist(self) -> None:
        manifest = json.loads((DIST_DIR / "manifest.json").read_text(encoding="utf-8"))
        styles = {style["id"]: style for style in manifest["styles"]}
        self.assertIn(manifest["defaultStyle"], styles)
        self.assertTrue(manifest["months"])
        for style in styles.values():
            self.assertTrue((DIST_DIR / urlsplit(style["sprite"]).path).is_file(), style["id"])
        for month, entry in manifest["months"].items():
            for style_id in entry["styles"]:
                self.assertIn(style_id, styles)
                tile = DIST_DIR / "tiles" / style_id / f"{month}.webp"
                self.assertTrue(tile.is_file(), str(tile))

    def test_no_markdown_docs_in_dist(self) -> None:
        stray_docs = [str(p.relative_to(DIST_DIR)) for p in sorted(DIST_DIR.rglob("*.md"))]
        self.assertEqual(stray_docs, [])
