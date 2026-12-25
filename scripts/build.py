#!/usr/bin/env python3
"""Render data/publications.json into index.html. Standard library only."""
import datetime as dt
import hashlib
import json
from collections import Counter, defaultdict
from html import escape
from pathlib import Path
from string import Template

ROOT = Path(__file__).resolve().parent.parent
ORDER = ["smbCloud", "Onde Inference", "Ed", "siGit", "SplitFire AI", "More"]
FIRST_YEAR = 2023  # anything older shares one "earlier" column


def month(d):
    return dt.date.fromisoformat(d).strftime("%b %Y")


def short(n):
    if n >= 10000:
        return "%dk" % round(n / 1000)
    return "%.1fk" % (n / 1000) if n >= 1000 else str(n)


def meta(i):
    parts = [i["registry"], "first published " + month(i["first"])]
    if i["registry"] in ("GitHub", "Swift"):
        parts[1] = "repository created " + month(i["first"])
    if i["downloads"] is not None:
        parts.append("{:,} downloads".format(i["downloads"]))
    if i["fork"]:
        parts.append("republished fork")
    if i["retired"]:
        parts.append("retired name")
    return ", ".join(parts)


def timeline(pubs, as_of, variant):
    """One row per family; each publication is a dot in the month (wide) or quarter (narrow) it first shipped."""
    wide = variant == "wide"
    step = 1 if wide else 3
    width, label_w, earlier_w = (1120, 150, 48) if wide else (360, 0, 26)
    pitch, r = (9.6, 4) if wide else (9.2, 3.7)
    across = 2
    end = dt.date.fromisoformat(as_of)
    slots = ((end.year - FIRST_YEAR) * 12 + end.month - 1) // step + 1
    x0 = label_w + earlier_w
    slot_w = (width - x0 - 4) / slots

    def slot(d):
        d = dt.date.fromisoformat(d)
        return -1 if d.year < FIRST_YEAR else ((d.year - FIRST_YEAR) * 12 + d.month - 1) // step

    def centre(s):
        return label_w + earlier_w / 2 - 4 if s < 0 else x0 + (s + .5) * slot_w

    rows = defaultdict(lambda: defaultdict(list))
    for i in pubs:
        rows[i["family"]][slot(i["first"])].append(i)

    body, y = [], 6
    for fam in ORDER:
        if fam not in rows:
            continue
        cols = rows[fam]
        tall = max(-(-len(v) // across) for v in cols.values())
        head = 0 if wide else 20
        h = max(tall * pitch + 14, 34)
        base = y + head + h - 7
        total = sum(len(v) for v in cols.values())
        if wide:
            body.append('<text class="fam" x="0" y="%.1f">%s <tspan class="count">%d</tspan></text>' % (base - 1, escape(fam), total))
        else:
            body.append('<text class="fam" x="0" y="%.1f">%s <tspan class="count">%d</tspan></text>' % (y + 14, escape(fam), total))
        body.append('<line class="base" x1="%d" y1="%.1f" x2="%d" y2="%.1f"/>' % (label_w, base + 2, width, base + 2))
        for s, items in sorted(cols.items()):
            for n, i in enumerate(sorted(items, key=lambda i: (i["fork"], i["first"], i["name"]))):
                in_row = min(across, len(items) - n // across * across)
                cx = centre(s) + (n % across - (in_row - 1) / 2) * pitch
                cy = base - 3 - (n // across) * pitch
                delay = (s + 1) * step * 14
                body.append(
                    '<a href="%s" data-name="%s" data-meta="%s" aria-label="%s, %s">'
                    '<circle class="d%s" cx="%.1f" cy="%.1f" r="%s" style="--t:%dms"/></a>'
                    % (escape(i["url"]), escape(i["name"]), escape(meta(i)), escape(i["name"]), escape(meta(i)),
                       " fork" if i["fork"] else "", cx, cy, r - (.6 if i["fork"] else 0), delay))
        y = base + (16 if wide else 14)

    axis = ['<text class="axis" x="%.1f" y="%.1f" text-anchor="middle">%s</text>'
            % (centre(-1), y + 8, "earlier" if wide else "…")]
    for year in range(FIRST_YEAR, end.year + 1):
        s = (year - FIRST_YEAR) * 12 // step
        x = x0 + s * slot_w
        axis.append('<line class="tick" x1="%.1f" y1="%.1f" x2="%.1f" y2="%.1f"/>' % (x, y - 8, x, y - 2))
        axis.append('<text class="axis" x="%.1f" y="%.1f">%d</text>' % (x, y + 8, year))
    return ('<svg class="%s" viewBox="0 0 %d %d" role="group" aria-label="Publications by first release date, one row per product family">%s%s</svg>'
            % (variant, width, y + 16, "".join(body), "".join(axis)))


def bar(label, url, value, top, shown, cls="", tip=""):
    return ('<li%s><a href="%s">%s</a><span class="track"><span class="fill" style="width:%.2f%%"></span></span>'
            '<span class="value" title="%s">%s</span></li>'
            % (' class="%s"' % cls if cls else "", escape(url), escape(label), 100 * value / top, escape(tip), shown))


def slug(repo):
    return "pr-" + repo.replace("/", "-").replace(".", "-").lower()


def build():
    data = json.loads((ROOT / "data" / "publications.json").read_text())
    pubs, prs, as_of = data["publications"], data["upstream"], data["as_of"]

    crates = [i for i in pubs if i["registry"] == "crates.io"]
    total = sum(i["downloads"] for i in crates)
    forked = sum(i["downloads"] for i in crates if i["fork"])
    top = sorted(crates, key=lambda i: -i["downloads"])[:12]
    downloads = "".join(bar(i["name"], i["url"], i["downloads"], top[0]["downloads"], short(i["downloads"]),
                            "fork" if i["fork"] else "", "{:,} downloads".format(i["downloads"])) for i in top)

    by_repo = defaultdict(list)
    for p in prs:
        by_repo[p["repo"]].append(p)
    ranked = sorted(by_repo.items(), key=lambda kv: (-len(kv[1]), kv[0].lower()))
    shown = ranked[:12]
    upstream = "".join(bar(repo, "#" + slug(repo), len(v), len(ranked[0][1]), str(len(v))) for repo, v in shown)

    blocks = []
    for repo, items in ranked:
        rows = "".join('<li><a href="%s">%s</a> <time datetime="%s">%s</time></li>'
                       % (escape(p["url"]), escape(p["title"]), p["merged"], month(p["merged"])) for p in items)
        blocks.append('<details id="%s"><summary>%s <span class="count">%d</span></summary><ul>%s</ul></details>'
                      % (slug(repo), escape(repo), len(items), rows))

    groups = []
    for fam in ORDER:
        items = sorted((i for i in pubs if i["family"] == fam), key=lambda i: (i["first"], i["name"]), reverse=True)
        if not items:
            continue
        rows = []
        for i in items:
            flags = "".join('<span class="flag">%s</span>' % t for t, on in (("fork", i["fork"]), ("retired", i["retired"])) if on)
            rows.append(
                '<tr data-family="%s" data-registry="%s"><th scope="row"><a href="%s">%s</a>%s<p>%s</p></th>'
                '<td>%s</td><td><time datetime="%s">%s</time></td><td class="num">%s</td></tr>'
                % (escape(fam), escape(i["registry"]), escape(i["url"]), escape(i["name"]), flags,
                   escape(i["description"]), escape(i["registry"]), i["first"], month(i["first"]),
                   "" if i["downloads"] is None else "{:,}".format(i["downloads"])))
        groups.append('<table><caption>%s <span class="count">%d</span></caption><thead><tr><th scope="col">Name</th>'
                      '<th scope="col">Registry</th><th scope="col">First published</th><th scope="col" class="num">Downloads</th>'
                      '</tr></thead><tbody>%s</tbody></table>' % (escape(fam), len(items), "".join(rows)))

    registries = Counter(i["registry"] for i in pubs)
    options = lambda names: "".join("<option>%s</option>" % escape(n) for n in names)
    since = min(i["first"] for i in pubs)[:4]
    version = hashlib.sha1(b"".join((ROOT / "assets" / f).read_bytes() for f in ("site.css", "site.js"))).hexdigest()[:8]
    html = Template((ROOT / "src" / "template.html").read_text()).substitute(
        version=version,
        description="%d open-source publications and %d merged pull requests, by Seto Elkahfi in Stockholm." % (len(pubs), len(prs)),
        summary="%d publications on %d registries and GitHub since %s. Each dot is one. Point at it for details, or click to open it."
                % (len(pubs), len([r for r in registries if r not in ("GitHub", "Swift")]), since),
        timeline_wide=timeline(pubs, as_of, "wide"),
        timeline_narrow=timeline(pubs, as_of, "narrow"),
        downloads_note="%s downloads across %d crates, including %s for forks (hollow bars). Counts include CI and mirrors."
                       % (short(total), len(crates), short(forked)),
        downloads=downloads,
        upstream_note='%d pull requests merged in %d projects I don\'t own. <a href="#upstream">See them all</a>.' % (len(prs), len(ranked)),
        upstream=upstream,
        family_options=options(f for f in ORDER if any(i["family"] == f for i in pubs)),
        registry_options=options(sorted(registries, key=str.lower)),
        list="".join(groups),
        prs="".join(blocks),
        as_of=dt.date.fromisoformat(as_of).strftime("%-d %B %Y"),
    )
    (ROOT / "index.html").write_text(html)
    print("index.html: %d kB" % (len(html.encode()) // 1024))


if __name__ == "__main__":
    build()
