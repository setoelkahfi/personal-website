#!/usr/bin/env python3
"""Collect every open-source publication into data/publications.json.

Reads public registries and GitHub (through `gh`). The rules for what counts
live in scripts/curation.json. Standard library only.
"""
import base64
import datetime as dt
import json
import re
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "data" / "publications.json"
LICENCES = ROOT / "data" / ".licences.json"
HISTORY = ROOT / "data" / ".history.json"  # crates.io histories, reused within a day
WINDOW = 89  # days ending yesterday: crates.io serves 90 including today
CFG = json.loads((ROOT / "scripts" / "curation.json").read_text())
AGENT = {"User-Agent": "publications-collector/1.0"}


def get(url, raw=False, tries=3):
    for attempt in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=AGENT), timeout=20) as r:
                body = r.read()
                if body[:2] == b"\x1f\x8b":
                    import gzip
                    body = gzip.decompress(body)
                return body.decode() if raw else json.loads(body)
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return None
            if attempt == tries - 1:
                raise
        except OSError:
            if attempt == tries - 1:
                raise
        time.sleep(2 * (attempt + 1))


def gh(*args, optional=None):
    out = subprocess.run(["gh", "api", *args], capture_output=True, text=True, timeout=60)
    if out.returncode:
        if optional and optional in out.stderr:
            return None
        sys.exit("gh api %s failed: %s" % (args, out.stderr.strip()))
    return json.loads(out.stdout)


def item(registry, name, first, url, licence, description="", downloads=None, repo=None, kind="package"):
    return {"registry": registry, "name": name, "first": first[:10], "url": url, "licence": licence,
            "description": (description or "").strip(), "downloads": downloads, "repo": repo, "kind": kind}


def crates(cache):
    found, page = [], 1
    while True:
        data = get("https://crates.io/api/v1/crates?user_id=%d&per_page=100&page=%d" % (CFG["crates_user_id"], page))
        found += data["crates"]
        if len(found) >= data["meta"]["total"]:
            break
        page += 1
    out = []
    for c in found:
        key = ("crates.io", c["name"], c["max_version"])
        licence = cache.get(key)
        if licence is None:
            time.sleep(1)  # crates.io crawler policy: one request per second
            v = get("https://crates.io/api/v1/crates/%s/%s" % (c["name"], c["max_version"]))
            licence = (v or {}).get("version", {}).get("license") or ""
        i = item("crates.io", c["name"], c["created_at"], "https://crates.io/crates/" + c["name"], licence,
                 c["description"], c["downloads"], c["repository"])
        i["version"] = c["max_version"]
        out.append(i)
        cache[key] = licence
        LICENCES.write_text(json.dumps([[*k, v] for k, v in cache.items() if k[0] == "crates.io"]))
    return out


def npm_one(name):
    d = get("https://registry.npmjs.org/" + urllib.parse.quote(name, safe="@"))
    lic = d.get("license") or d["versions"][d["dist-tags"]["latest"]].get("license") or ""
    return item("npm", name, d["time"]["created"], "https://www.npmjs.com/package/" + name, lic,
                d.get("description"), repo=(d.get("repository") or {}).get("url"))


def npm():
    d = get("https://registry.npmjs.org/-/v1/search?size=250&text=maintainer:" + CFG["npm_maintainer"])
    if d["total"] > len(d["objects"]):
        sys.exit("npm search is truncated; add paging")
    names = [o["package"]["name"] for o in d["objects"]]
    # Per-platform binaries are part of their parent package.
    names = [n for n in names if not re.search(r"-(darwin|linux|win32|windows)-(arm64|x64)$", n)]
    with ThreadPoolExecutor(8) as pool:
        return list(pool.map(npm_one, names))


def pypi_one(name):
    d = get("https://pypi.org/pypi/%s/json" % name)
    if not d:
        sys.exit("pypi package %s not found" % name)
    info = d["info"]
    first = min(f["upload_time"] for files in d["releases"].values() for f in files)
    lic = info.get("license_expression") or (info.get("license") or "").split("\n")[0]
    if not lic:
        lic = " ".join(c.split(" :: ")[-1] for c in info.get("classifiers", []) if c.startswith("License"))
    return item("PyPI", name, first, "https://pypi.org/project/%s/" % name, lic, info.get("summary"),
                repo=(info.get("project_urls") or {}).get("Repository"))


def gem_one(name):
    d = get("https://rubygems.org/api/v1/gems/%s.json" % name)
    versions = get("https://rubygems.org/api/v1/versions/%s.json" % name)
    return item("RubyGems", name, min(v["created_at"] for v in versions), d["project_uri"],
                " OR ".join(d.get("licenses") or []), d.get("info"), d.get("downloads"), d.get("source_code_uri"))


def nuget():
    d = get("https://azuresearch-usnc.nuget.org/query?take=100&q=owner:" + CFG["nuget_owner"])
    out = []
    for p in d["data"]:
        low = p["id"].lower()
        index = get("https://api.nuget.org/v3/registration5-gz-semver2/%s/index.json" % low)
        entries = []
        for page in index["items"]:
            entries += page.get("items") or get(page["@id"])["items"]
        cats = [e["catalogEntry"] for e in entries]
        # Unlisted versions report a 1900 publish date.
        first = min(c["published"] for c in cats if c["published"] > "2000")
        out.append(item("NuGet", p["id"], first, "https://www.nuget.org/packages/" + p["id"],
                        cats[-1].get("licenseExpression") or "", p.get("description"), p["totalDownloads"],
                        p.get("projectUrl")))
    return out


def pub_one(name):
    d = get("https://pub.dev/api/packages/" + name)
    spec = d["latest"]["pubspec"]
    repo = spec.get("repository")
    m = re.match(r"https://github\.com/([^/]+/[^/#]+)", repo or "")
    lic = (gh("repos/" + m.group(1)).get("license") or {}).get("spdx_id", "") if m else ""
    return item("pub.dev", name, min(v["published"] for v in d["versions"]),
                "https://pub.dev/packages/" + name, lic, spec.get("description"), repo=repo)


def maven_one(artifact):
    group = CFG["maven"]["group"]
    base = "https://repo1.maven.org/maven2/%s/%s/" % (group.replace(".", "/"), artifact)
    listing = get(base, raw=True)
    versions = re.findall(r'href="([0-9][^"/]*)/"[^\n]*?(\d{4}-\d\d-\d\d)', listing)
    first_date = min(d for _, d in versions)
    latest = max(versions, key=lambda v: v[1])[0]
    pom = get("%s%s/%s-%s.pom" % (base, latest, artifact, latest), raw=True)
    lic = " OR ".join(re.findall(r"<license>\s*<name>([^<]+)</name>", pom))
    desc = re.search(r"<description>([^<]*)</description>", pom)
    return item("Maven", "%s:%s" % (group, artifact), first_date,
                "https://central.sonatype.com/artifact/%s/%s" % (group, artifact), lic,
                desc.group(1) if desc else "")


def winget_one(entry):
    """A package in microsoft/winget-pkgs, dated by the first merge of its manifests."""
    name, folder = entry
    root = "repos/microsoft/winget-pkgs/"
    path = "manifests/" + folder
    commits = gh(root + "commits?per_page=100&path=" + path)
    if len(commits) == 100:
        sys.exit("winget history for %s is truncated; add paging" % name)
    first = min(c["commit"]["committer"]["date"] for c in commits)
    versions = [e["name"] for e in gh(root + "contents/" + path) if e["type"] == "dir"]
    latest = max(versions, key=lambda v: [int(n) if n.isdigit() else 0 for n in v.split(".")])
    manifest = gh(root + "contents/%s/%s/%s.locale.en-US.yaml" % (path, latest, name))
    text = base64.b64decode(manifest["content"]).decode("utf-8-sig")
    field = lambda key: (re.search(r"^%s: *(.+)$" % key, text, re.M) or [None, ""])[1].strip()
    return item("winget", name, first, "https://github.com/microsoft/winget-pkgs/tree/master/" + path,
                field("License"), field("ShortDescription"))


def first_commit(repo, path):
    commits = gh("repos/%s/commits?per_page=100&path=%s" % (repo, path))
    if len(commits) == 100:
        sys.exit("history of %s in %s is truncated; add paging" % (path, repo))
    return min(c["commit"]["committer"]["date"] for c in commits)


def read_file(repo, path):
    found = gh("repos/%s/contents/%s" % (repo, path))
    return base64.b64decode(found["content"]).decode("utf-8-sig")


def tap_one(registry, entry):
    """A Homebrew formula or a Scoop manifest, dated by its first commit."""
    repo, name = entry
    owner = repo.split("/")[0]
    brew = registry == "Homebrew"
    path = ("Formula/%s.rb" if brew else "bucket/%s.json") % name
    text = read_file(repo, path)
    if brew:
        lic = re.search(r"^\s*license\s+(.+)$", text, re.M)
        lic = " OR ".join(re.findall(r"""["']([^"']+)["']""", lic.group(1))) if lic else ""
        desc = re.search(r"""^\s*desc\s+(["'])(.+)\1""", text, re.M)
        desc = desc.group(2) if desc else ""
        full = "%s/tap/%s" % (owner, name)
    else:
        d = json.loads(text)
        lic = d["license"] if isinstance(d.get("license"), str) else ""
        lic, desc, full = lic.replace("|", " OR "), d.get("description"), "%s/%s" % (owner, name)
    return item(registry, full, first_commit(repo, path), "https://github.com/%s/blob/HEAD/%s" % (repo, path),
                lic, desc)


def mcp_one(name):
    """A server in the official MCP Registry, dated by its earliest version."""
    base = "https://registry.modelcontextprotocol.io/v0/servers/%s/versions" % urllib.parse.quote(name, safe="")
    found = get(base)
    if not found:
        sys.exit("MCP server %s not found" % name)
    meta = lambda s: s["_meta"]["io.modelcontextprotocol.registry/official"]
    latest = next(s["server"] for s in found["servers"] if meta(s)["isLatest"])
    repo = latest["repository"]["url"]
    r = gh("repos/" + repo.split("github.com/")[1])
    return item("MCP Registry", name, min(meta(s)["publishedAt"] for s in found["servers"]),
                "https://registry.modelcontextprotocol.io/?q=" + urllib.parse.quote(name, safe=""),
                repo_licence(r), latest.get("description"), repo=repo)


def acp_one(name):
    """An agent in the Agent Client Protocol registry, dated by its first merge."""
    repo, path = "agentclientprotocol/registry", name + "/agent.json"
    d = json.loads(read_file(repo, path))
    return item("ACP Registry", name, first_commit(repo, path),
                "https://github.com/%s/tree/HEAD/%s" % (repo, name), d.get("license"), d.get("description"),
                repo=d.get("repository"))


def huggingface():
    out = []
    for author in CFG["huggingface"]:
        for kind, path in (("models", ""), ("datasets", "datasets/")):
            for m in get("https://huggingface.co/api/%s?author=%s&full=true&limit=100" % (kind, author)):
                lic = next((t.split(":", 1)[1] for t in m.get("tags", []) if t.startswith("license:")), "")
                out.append(item("Hugging Face", m["id"], m["createdAt"], "https://huggingface.co/" + path + m["id"],
                                lic, (m.get("cardData") or {}).get("pretty_name"), kind=kind[:-1]))
    return out


def repo_licence(r):
    """The SPDX id GitHub reports, or the one the licence file opens with."""
    lic = (r.get("license") or {}).get("spdx_id") or ""
    if lic in ("", "NOASSERTION"):
        found = gh("repos/%s/license" % r["full_name"], optional="HTTP 404")
        text = base64.b64decode(found["content"]).decode() if found else ""
        lic = "Apache-2.0" if "Apache License" in text[:200] else "MIT" if text.startswith("MIT") else ""
    return lic


def repo_one(entry):
    full, registry = entry
    r = gh("repos/" + full)
    return item(registry, r["name"], r["created_at"], r["html_url"], repo_licence(r), r.get("description"),
                repo=r["html_url"], kind="repository")


def swift_packages():
    """Own repositories listed on the Swift Package Index."""
    listed = get("https://raw.githubusercontent.com/SwiftPackageIndex/PackageList/main/packages.json")
    owners = {o.lower() for o in CFG["owners"]}
    out = []
    for url in listed:
        m = re.match(r"https://github\.com/([^/]+)/(.+?)(?:\.git)?$", url)
        if not m or m.group(1).lower() not in owners:
            continue
        r = gh("repos/%s/%s" % m.groups())
        out.append(item("Swift Package Index", r["name"], r["created_at"],
                        "https://swiftpackageindex.com/" + r["full_name"], repo_licence(r), r.get("description"),
                        repo=r["html_url"], kind="repository"))
    return out


def release_one(r):
    releases, page = [], 1
    while True:
        batch = gh("repos/%s/releases?per_page=100&page=%d" % (r["full_name"], page))
        releases += batch
        if len(batch) < 100:
            break
        page += 1
    # Checksums and signatures ride along with a download, so they are not counted.
    count = sum(a["download_count"] for rel in releases for a in rel["assets"]
                if not a["name"].endswith((".sha256", ".sig", ".asc", ".pem")))
    if not count:
        return None
    first = min(rel["published_at"] for rel in releases if rel["published_at"])
    return item("GitHub Releases", r["name"], first, r["html_url"] + "/releases", repo_licence(r),
                r.get("description"), count, r["html_url"], kind="repository")


def github_releases():
    repos = []
    for owner in CFG["owners"]:
        page = 1
        while True:
            batch = gh("users/%s/repos?type=owner&per_page=100&page=%d" % (owner, page))
            repos += [r for r in batch if not r["fork"] and not r["private"]]
            if len(batch) < 100:
                break
            page += 1
    with ThreadPoolExecutor(8) as pool:
        return [i for i in pool.map(release_one, repos) if i]


def window():
    today = dt.date.today()
    return [(today - dt.timedelta(days=n)).isoformat() for n in range(WINDOW, 0, -1)]


def crates_history(pubs):
    """Daily downloads per crate."""
    today = dt.date.today().isoformat()
    cache = json.loads(HISTORY.read_text()) if HISTORY.exists() else {}
    if cache.get("day") != today:
        cache = {"day": today, "crates": {}}
    out = {}
    for i in pubs:
        rows = cache["crates"].get(i["name"])
        if rows is None:
            time.sleep(1)  # crates.io crawler policy: one request per second
            d = get("https://crates.io/api/v1/crates/%s/downloads" % i["name"])
            rows = [[r["date"], r["downloads"]] for r in d["version_downloads"] + d["meta"]["extra_downloads"]]
            cache["crates"][i["name"]] = rows
            HISTORY.write_text(json.dumps(cache))
        days = dict.fromkeys(window(), 0)
        for day, n in rows:
            if day in days:
                days[day] += n
        out[i["name"]] = list(days.values())
    return out


def npm_history(pubs):
    """Daily downloads per package. Also sets each package's all-time total."""
    last = dt.date.today() - dt.timedelta(days=1)
    out = {}
    for i in pubs:
        days = dict.fromkeys(window(), 0)
        i["downloads"] = 0
        start = dt.date.fromisoformat(i["first"])
        # One request covers at most 18 months, so walk a year at a time.
        while start <= last:
            end = min(start + dt.timedelta(days=364), last)
            time.sleep(1)
            d = get("https://api.npmjs.org/downloads/range/%s:%s/%s" % (start, end, i["name"]), tries=6)
            for r in (d or {}).get("downloads", []):
                i["downloads"] += r["downloads"]
                if r["day"] in days:
                    days[r["day"]] += r["downloads"]
            start = end + dt.timedelta(days=1)
        out[i["name"]] = list(days.values())
    return out


def pypi_history(pubs):
    """Daily downloads per package, without mirrors, and the total of what pypistats keeps."""
    out, total = {}, 0
    for i in pubs:
        days = dict.fromkeys(window(), 0)
        time.sleep(2)
        d = get("https://pypistats.org/api/packages/%s/overall?mirrors=false" % i["name"], tries=6)
        for r in d["data"]:
            if r["category"] != "without_mirrors":
                continue
            total += r["downloads"]
            if r["date"] in days:
                days[r["date"]] += r["downloads"]
        out[i["name"]] = list(days.values())
    return out, total


def add(series):
    return [sum(day) for day in zip(*series)] or [0] * WINDOW


def downloads(pubs):
    by = {}
    for i in pubs:
        by.setdefault(i["registry"], []).append(i)
    with ThreadPoolExecutor(3) as pool:
        crates_job = pool.submit(crates_history, by.get("crates.io", []))
        npm_job = pool.submit(npm_history, by.get("npm", []))
        pypi_job = pool.submit(pypi_history, by.get("PyPI", []))
        daily = {"crates.io": crates_job.result(), "npm": npm_job.result()}
        daily["PyPI"], pypi_total = pypi_job.result()

    count = lambda name: sum(i["downloads"] or 0 for i in by.get(name, []))
    out = {name: {"total": count(name), "period": "all time"} for name in ("crates.io", "npm", "NuGet", "RubyGems", "GitHub Releases")}
    out["PyPI"] = {"total": pypi_total, "period": "last 180 days"}
    for name, series in daily.items():
        out[name]["daily"] = add(series.values())
    total = 0
    for i in by.get("Hugging Face", []):
        kind = "datasets" if i["kind"] == "dataset" else "models"
        total += get("https://huggingface.co/api/%s/%s?expand[]=downloadsAllTime" % (kind, i["name"]))["downloadsAllTime"]
    out["Hugging Face"] = {"total": total, "period": "all time"}
    out["pub.dev"] = {"total": sum(get("https://pub.dev/api/packages/%s/score" % i["name"])["downloadCount30Days"]
                                   for i in by.get("pub.dev", [])), "period": "last 30 days"}

    # The home page: own work only, so forks are left out.
    projects = []
    for label in CFG["projects"]:
        own = [i for i in pubs if i["family"] == label and not i["fork"]]
        projects.append({
            "name": label,
            "total": sum(i["downloads"] or 0 for i in own if i["registry"] in ("crates.io", "npm", "NuGet", "RubyGems", "GitHub Releases")),
            "daily": add(daily[i["registry"]][i["name"]] for i in own if i["registry"] in daily),
        })
    return {"days": window(), "registries": out, "projects": projects}


def family(name):
    for label, prefixes in CFG["families"]:
        hit = False
        for p in prefixes:
            if p.endswith("!") and name.startswith(p[:-1]):
                break
            if name.startswith(p):
                hit = True
        else:
            if hit:
                return label
    return "More"


def main():
    OUT.parent.mkdir(exist_ok=True)
    cache = {}
    if LICENCES.exists():
        cache = {tuple(r[:3]): r[3] for r in json.loads(LICENCES.read_text()) if r[3]}
    if OUT.exists():
        for i in json.loads(OUT.read_text())["publications"]:
            if i.get("version") and i["licence"]:
                cache[(i["registry"], i["name"], i["version"])] = i["licence"]
    with ThreadPoolExecutor(12) as pool:
        jobs = [pool.submit(crates, cache), pool.submit(npm), pool.submit(nuget), pool.submit(huggingface),
                pool.submit(swift_packages), pool.submit(github_releases)]
        singles = [pool.submit(f, a) for f, args in (
            (pypi_one, CFG["pypi"]), (gem_one, CFG["gems"]), (pub_one, CFG["pub"]),
            (maven_one, CFG["maven"]["artifacts"]), (repo_one, CFG["repos"]),
            (winget_one, CFG["winget"]), (mcp_one, CFG["mcp"]), (acp_one, CFG["acp"])) for a in args]
        singles += [pool.submit(tap_one, registry, entry) for registry, key in (("Homebrew", "homebrew"), ("Scoop", "scoop"))
                    for entry in CFG[key]]
        found = [i for j in jobs for i in j.result()] + [s.result() for s in singles]
    kept, excluded = [], []
    for i in found:
        reason = CFG["exclude"].get(i["name"])
        if not reason and (not i["licence"] or i["licence"].upper().startswith(("SEE LICENSE", "UNLICENSED"))):
            reason = "no open-source licence declared"
        if reason:
            excluded.append({"registry": i["registry"], "name": i["name"], "reason": reason})
            continue
        owner_path = i["repo"].split("github.com/")[-1] if i["kind"] == "repository" else i["name"]
        i["family"] = family(owner_path)
        i["fork"] = i["name"].startswith(tuple(CFG["fork_prefixes"]))
        i["retired"] = i["name"].startswith(tuple(CFG["retired_prefixes"]))
        kept.append(i)
    kept.sort(key=lambda i: (i["first"], i["registry"], i["name"]))
    OUT.parent.mkdir(exist_ok=True)
    history = downloads(kept)
    OUT.write_text(json.dumps({"as_of": dt.date.today().isoformat(), "publications": kept, "downloads": history,
                               "excluded": excluded}, indent=1) + "\n")
    print("%d publications, %d excluded" % (len(kept), len(excluded)))
    for e in excluded:
        print("  excluded %(registry)s %(name)s: %(reason)s" % e)


if __name__ == "__main__":
    main()
