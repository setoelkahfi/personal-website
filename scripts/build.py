#!/usr/bin/env python3
"""Render data/publications.json into index.html. Standard library only."""
import datetime as dt
import hashlib
import json
from collections import defaultdict
from html import escape
from pathlib import Path
from string import Template

ROOT = Path(__file__).resolve().parent.parent
ORDER = ["smbCloud", "Onde Inference", "Ed", "siGit", "SplitFire AI", "More"]
FIRST_YEAR = 2023  # anything older shares one "earlier" column
# Filter order. A registry missing from this list is added before "All".
REGISTRIES = ["crates.io", "NuGet", "PyPI", "npm", "RubyGems", "pub.dev", "Maven", "Swift Package Index", "Hugging Face", "winget", "Homebrew", "Scoop", "MCP Registry", "ACP Registry", "GitHub Releases", "GitHub"]


def month(d):
    return dt.date.fromisoformat(d).strftime("%b %Y")


def meta(i):
    parts = [i["registry"], "first published " + month(i["first"])]
    if i["registry"] in ("GitHub", "Swift Package Index"):
        parts[1] = "repository created " + month(i["first"])
    if i["downloads"] is not None:
        parts.append("{:,} downloads".format(i["downloads"]))
    if i["fork"]:
        parts.append("republished fork")
    if i["retired"]:
        parts.append("retired name")
    return ", ".join(parts)


def timeline(pubs, as_of, variant, label):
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
    return ('<svg class="%s" viewBox="0 0 %d %d" role="group" aria-label="%s packages by first release date, one row per product family">%s%s</svg>'
            % (variant, width, y + 16, escape(label), "".join(body), "".join(axis)))


def day(d):
    return dt.date.fromisoformat(d).strftime("%-d %b")


def nice(n):
    """The next round number at or above n, for the top of the y axis."""
    step = 10 ** (len(str(max(n, 1))) - 1)
    return next(step * m for m in (1, 2, 2.5, 4, 5, 6, 8, 10) if step * m >= n)


def compact_number(v, digits=1):
    return "%gk" % round(v / 1000, digits) if v >= 1000 else "%g" % v


def line(days, values, variant, label, high=None, dates=True):
    """Daily downloads as one line over a light fill. Passing `high` draws a short row
    on a scale shared with its neighbours."""
    row = high is not None
    if variant == "wide":
        width, height, left = (880, 112, 44) if row else (1120, 220, 54)
    else:
        width, height, left = (360, 104, 32) if row else (360, 180, 36)
    top, bottom, right = 10, height - 22, width - 6
    high = high or nice(max(values))
    x = lambda n: left + n * (right - left) / (len(values) - 1)
    y = lambda v: bottom - v / high * (bottom - top)
    points = " ".join("%.1f,%.1f" % (x(n), y(v)) for n, v in enumerate(values))
    parts = []
    for v in ((0, high) if row else (0, high / 2, high)):
        parts.append('<line class="base" x1="%d" y1="%.1f" x2="%d" y2="%.1f"/>' % (left, y(v), right, y(v)))
        parts.append('<text class="axis" x="%d" y="%.1f" text-anchor="end">%s</text>' % (left - 8, y(v) + 4, compact_number(v, 2)))
    ticks = (4 if variant == "wide" else 3) if dates else 0
    for t in range(ticks):
        n = round(t * (len(values) - 1) / (ticks - 1))
        anchor = "start" if t == 0 else "end" if t == ticks - 1 else "middle"
        parts.append('<text class="axis" x="%.1f" y="%d" text-anchor="%s">%s</text>' % (x(n), height - 4, anchor, day(days[n])))
    peak = max(range(len(values)), key=values.__getitem__)
    summary = "%s, %s to %s. Highest %s on %s. Use the arrow keys to read each day." % (
        label, day(days[0]), day(days[-1]), "{:,}".format(values[peak]), day(days[peak]))
    return ('<svg class="line %s" viewBox="0 0 %d %d" tabindex="0" role="img" aria-label="%s" data-values="%s" data-start="%s" data-left="%d" data-right="%d" data-top="%d" data-bottom="%d" data-high="%g">'
            '%s<polygon class="area" points="%d,%d %s %d,%d"/><polyline class="stroke" points="%s"/><circle class="at" r="4" cx="-9" cy="-9"/></svg>'
            % (variant, width, height, escape(summary), ",".join(map(str, values)), days[0], left, right, top, bottom, high,
               "".join(parts), left, bottom, points, right, bottom, points))


def names_list(names):
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]


def downloads(data, name):
    """The download total and, where a registry publishes daily counts, its line."""
    history, pubs = data["downloads"], data["publications"]
    regs = history["registries"]
    picked = list(regs) if name == "All" else [name] if name in regs else []
    if name == "All":
        picked = [r for r in picked if regs[r]["period"] == "all time" and regs[r]["total"]]
    if not picked:
        return ""
    total = sum(regs[r]["total"] for r in picked)
    note = []
    if name == "All":
        note.append("Totals from " + names_list(picked) + ".")
    if "GitHub Releases" in picked:
        note.append("Release downloads include automated installs.")
    forked = sum(i["downloads"] for i in pubs if i["fork"] and i["registry"] in picked)
    if forked:
        note.append("{:,} of them are for forks.".format(forked))
    daily = [r for r in (list(regs) if name == "All" else picked) if "daily" in regs[r]]
    graph = ""
    if not daily:
        note.append(name + " publishes no daily counts.")
    else:
        values = [sum(v) for v in zip(*(regs[r]["daily"] for r in daily))]
        label = "Daily downloads on " + names_list(daily)
        note.append(label + (", without mirrors." if daily == ["PyPI"] else "."))
        graph = "".join(line(history["days"], values, size, label) for size in ("wide", "narrow"))
    return ('<p class="total"><strong>%s</strong> downloads, %s</p><p class="note">%s</p>%s'
            % ("{:,}".format(total), regs[picked[0]]["period"], " ".join(note), graph))


def home(data):
    """One download line per selected project, all on the same scale."""
    days = data["downloads"]["days"]
    projects = sorted(data["downloads"]["projects"], key=lambda p: -p["total"])
    high = nice(max(max(p["daily"]) for p in projects))
    rows = []
    for n, p in enumerate(projects):
        graph = "".join(line(days, p["daily"], size, "Daily downloads of " + p["name"], high, n == len(projects) - 1)
                        for size in ("wide", "narrow"))
        rows.append('<div class="project" data-registry="project:%s"><h2>%s</h2><p><strong>%s</strong> downloads</p>%s</div>'
                    % (escape(p["name"]), escape(p["name"]), "{:,}".format(p["total"]), graph))
    return {"projects": "".join(rows)}


def statistics(data):
    pubs, as_of = data["publications"], data["as_of"]
    present = {i["registry"] for i in pubs}
    names = [r for r in REGISTRIES if r in present] + sorted(present - set(REGISTRIES)) + ["All"]
    filters, panels, rules = [], [], []
    for n, name in enumerate(names):
        items = [i for i in pubs if name in ("All", i["registry"])]
        filters.append('<input type="radio" name="registry" id="r%d"%s><label for="r%d">%s <span>%d</span></label>'
                       % (n, " checked" if n == 0 else "", n, escape(name), len(items)))
        panels.append('<div class="panel p%d" data-registry="%s">%s%s'
                      '<p class="caption">One dot is one package, by the month it was first published. Hollow dots are forks.</p></div>'
                      % (n, escape(name), timeline(items, as_of, "wide", name), timeline(items, as_of, "narrow", name)))
        rules.append("body:has(#r%d:checked) .p%d{display:block}" % (n, n))
    # Downloads have their own filter, over the registries that publish a count.
    channels, totals = [], []
    for name in names:
        body = downloads(data, name)
        if not body:
            continue
        n = len(channels)
        regs = data["downloads"]["registries"]
        total = sum(r["total"] for r in regs.values() if r["period"] == "all time") if name == "All" else regs[name]["total"]
        channels.append('<input type="radio" name="channel" id="c%d"%s><label for="c%d">%s <span>%s</span></label>'
                        % (n, " checked" if n == 0 else "", n, escape(name), compact_number(total)))
        totals.append('<div class="panel d%d" data-registry="%s">%s</div>' % (n, escape(name), body))
        rules.append("body:has(#c%d:checked) .d%d{display:block}" % (n, n))
    return {"rules": "".join(rules), "filters": "".join(filters), "panels": "".join(panels),
            "channels": "".join(channels), "totals": "".join(totals)}


TAGLINE = "Just a developer building open-source developer tools and on-device AI"
# path, fragment, heading, title, values for the fragment
PAGES = [
    ("", "home", "Seto Elkahfi", "Seto Elkahfi", home),
    ("all/", "all", "All statistics", "All statistics, Seto Elkahfi", statistics),
    ("about/", "about", "About", "About, Seto Elkahfi", None),
    ("contact/", "contact", "Contact", "Contact, Seto Elkahfi", None),
]
NAV = [("/", "Home"), ("/all/", "All"), ("/about/", "About"), ("/contact/", "Contact")]


def build():
    data = json.loads((ROOT / "data" / "publications.json").read_text())
    version = hashlib.sha1(b"".join((ROOT / "assets" / f).read_bytes() for f in ("site.css", "site.js"))).hexdigest()[:8]
    layout = Template((ROOT / "src" / "template.html").read_text())
    for path, fragment, heading, title, fill in PAGES:
        values = fill(data) if fill else {}
        content = Template((ROOT / "src" / (fragment + ".html")).read_text()).substitute(values)
        nav = "".join('<a href="%s"%s>%s</a>' % (href, ' aria-current="page"' if href == "/" + path else "", text)
                      for href, text in NAV)
        html = layout.substitute(
            version=version, title=title, description=TAGLINE, path=path, rules=values.get("rules", ""),
            nav=nav, heading=heading, content=content, page=fragment,
            lede='<p class="lede">%s</p>' % TAGLINE.replace("on-device", '<span class="nowrap">on-device</span>') if not path else "",
            as_of=dt.date.fromisoformat(data["as_of"]).strftime("%-d %B %Y"))
        out = ROOT / path / "index.html"
        out.parent.mkdir(exist_ok=True)
        out.write_text(html)
        print("%sindex.html: %d kB" % (path, len(html.encode()) // 1024))


if __name__ == "__main__":
    build()
