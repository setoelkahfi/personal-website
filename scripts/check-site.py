#!/usr/bin/env python3
"""Check the servable files: they exist, local links and anchors resolve, the page
matches the data, and every publication is listed exactly once. Standard library only."""
import json
import sys
from collections import Counter
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parent.parent
SERVABLE = ["index.html", "favicon.svg", "og.png", "assets"]


class Page(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links, self.ids, self.listed, self.in_row_head = [], set(), [], False

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if a.get("id"):
            self.ids.add(a["id"])
        self.links += [v for k, v in attrs if k in ("href", "src") and v]
        if tag == "th" and a.get("scope") == "row":
            self.in_row_head = True
        elif tag == "a" and self.in_row_head:
            self.listed.append(a["href"])
            self.in_row_head = False


def main():
    errors = ["missing servable file: " + e for e in SERVABLE if not (ROOT / e).exists()]
    page = Page()
    page.feed((ROOT / "index.html").read_text(encoding="utf-8"))
    for link in page.links:
        parts = urlsplit(link)
        if parts.scheme or parts.netloc:
            continue
        if parts.path and not (ROOT / parts.path).is_file():
            errors.append("broken link " + link)
        if not parts.path and parts.fragment and parts.fragment not in page.ids:
            errors.append("missing anchor " + link)
    data = json.loads((ROOT / "data" / "publications.json").read_text())
    want, got = Counter(i["url"] for i in data["publications"]), Counter(page.listed)
    if want != got:
        errors.append("list differs from data: missing %s, extra %s" % (dict(want - got), dict(got - want)))
    if errors:
        print("\n".join(errors), file=sys.stderr)
        return 1
    print("ok: %d publications listed once each, local links resolve" % sum(want.values()))
    return 0


if __name__ == "__main__":
    sys.exit(main())
