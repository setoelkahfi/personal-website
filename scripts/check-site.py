#!/usr/bin/env python3
"""Check the servable files: they exist, local links and anchors resolve, the page
matches the data: each publication once in its registry's graph and once in All. Standard library only."""
import json
import sys
from collections import Counter
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parent.parent
PAGES = ["index.html", "all/index.html", "about/index.html", "contact/index.html"]
SERVABLE = PAGES + ["favicon.svg", "og.png", "assets"]


class Page(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links, self.ids, self.graphs, self.graph, self.lines = [], set(), {}, None, {}
        self.registry = None

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if a.get("id"):
            self.ids.add(a["id"])
        self.links += [v for k, v in attrs if k in ("href", "src") and v]
        if tag == "div" and "data-registry" in a:
            self.registry = a["data-registry"]
        elif tag == "svg" and "data-values" in a:
            self.graph = None
            self.lines[(self.registry, a["class"])] = [int(v) for v in a["data-values"].split(",")]
        elif tag == "svg" and self.registry:
            self.graph = self.graphs.setdefault((self.registry, a["class"]), Counter())
        elif tag == "a" and self.graph is not None:
            self.graph[a["href"]] += 1

    def handle_endtag(self, tag):
        if tag == "svg":
            self.graph = None


def main():
    errors = ["missing servable file: " + e for e in SERVABLE if not (ROOT / e).exists()]
    page, links = Page(), []
    for name in PAGES:
        page.links, page.registry, page.graph = [], None, None
        page.feed((ROOT / name).read_text(encoding="utf-8"))
        links += page.links
    for link in links:
        parts = urlsplit(link)
        if parts.scheme or parts.netloc:
            continue
        target = ROOT / parts.path.lstrip("/")
        if parts.path.endswith("/"):
            target = target / "index.html"
        if parts.path and not target.is_file():
            errors.append("broken link " + link)
        if not parts.path and parts.fragment and parts.fragment not in page.ids:
            errors.append("missing anchor " + link)
    data = json.loads((ROOT / "data" / "publications.json").read_text())
    data = json.loads((ROOT / "data" / "publications.json").read_text())
    pubs, regs = data["publications"], data["downloads"]["registries"]
    daily = {name: r["daily"] for name, r in regs.items() if "daily" in r}
    daily["All"] = [sum(v) for v in zip(*daily.values())]
    daily.update({"project:" + p["name"]: p["daily"] for p in data["downloads"]["projects"]})
    for name, values in daily.items():
        for size in ("line wide", "line narrow"):
            if page.lines.get((name, size)) != values:
                errors.append("%s %s does not match the data" % (name, size))
    for name in sorted({i["registry"] for i in pubs}) + ["All"]:
        want = Counter(i["url"] for i in pubs if name in ("All", i["registry"]))
        for size in ("wide", "narrow"):
            got = page.graphs.get((name, size), Counter())
            if want != got:
                errors.append("%s %s graph differs from data: missing %s, extra %s"
                              % (name, size, dict(want - got), dict(got - want)))
    if errors:
        print("\n".join(errors), file=sys.stderr)
        return 1
    print("ok: %d publications in every graph they belong to, local links resolve" % len(pubs))
    return 0


if __name__ == "__main__":
    sys.exit(main())
