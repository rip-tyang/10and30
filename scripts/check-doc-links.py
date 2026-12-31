"""Check relative Markdown links and heading fragments in repository docs."""

import re
import subprocess
from functools import cache
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urlsplit

from markdown_it import MarkdownIt

ROOT = Path(__file__).resolve().parents[1]
MARKDOWN = MarkdownIt()


class Document(HTMLParser):
    def __init__(self, text: str) -> None:
        super().__init__()
        self.links: list[str] = []
        self.anchors: set[str] = set()
        self.heading: list[str] | None = None
        self.feed(MARKDOWN.render(text))
        self.close()

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attributes = dict(attrs)
        if re.fullmatch(r"h[1-6]", tag):
            self.heading = []
        for anchor in (attributes.get("id"), attributes.get("name") if tag == "a" else None):
            if anchor:
                self.anchors.add(anchor)
        link = attributes.get("href") if tag == "a" else attributes.get("src") if tag == "img" else None
        if link:
            self.links.append(link)

    def handle_data(self, data: str) -> None:
        if self.heading is not None:
            self.heading.append(data)

    def handle_endtag(self, tag: str) -> None:
        if self.heading is None or not re.fullmatch(r"h[1-6]", tag):
            return
        heading = "".join(self.heading).strip().lower()
        slug = re.sub(r"[^\w -]", "", heading).replace(" ", "-")
        anchor = slug
        suffix = 1
        while anchor in self.anchors:
            anchor = f"{slug}-{suffix}"
            suffix += 1
        self.anchors.add(anchor)
        self.heading = None


@cache
def load_document(path: Path) -> Document:
    return Document(path.read_text(encoding="utf-8"))


def main() -> int:
    paths = subprocess.check_output(
        ["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard", "--", "*.md"],
        cwd=ROOT,
    ).decode().split("\0")
    failed = False
    for name in sorted(set(filter(None, paths))):
        doc = ROOT / name
        if not doc.is_file():
            continue
        for link in load_document(doc).links:
            url = urlsplit(link)
            if url.scheme or url.netloc or url.path.startswith("/"):
                continue
            target = (doc.parent / unquote(url.path)).resolve() if url.path else doc
            fragment = unquote(url.fragment)
            if not target.exists():
                print(f"{name}: missing link target {link}")
                failed = True
            elif fragment and target.suffix.lower() == ".md" and target.is_file():
                if fragment not in load_document(target).anchors:
                    print(f"{name}: missing heading or anchor {link}")
                    failed = True
    return int(failed)


if __name__ == "__main__":
    raise SystemExit(main())
