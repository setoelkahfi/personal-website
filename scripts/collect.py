#!/usr/bin/env python3
"""Collect every open-source publication into data/publications.json.

Reads public registries and GitHub (through `gh`). The rules for what counts
live in scripts/curation.json. Standard library only.
"""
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


def huggingface():
    out = []
    for author in CFG["huggingface"]:
        for kind, path in (("models", ""), ("datasets", "datasets/")):
            for m in get("https://huggingface.co/api/%s?author=%s&full=true&limit=100" % (kind, author)):
                lic = next((t.split(":", 1)[1] for t in m.get("tags", []) if t.startswith("license:")), "")
                out.append(item("Hugging Face", m["id"], m["createdAt"], "https://huggingface.co/" + path + m["id"],
                                lic, (m.get("cardData") or {}).get("pretty_name"), kind=kind[:-1]))
    return out


def repo_one(entry):
    full, registry = entry
    r = gh("repos/" + full)
    lic = (r.get("license") or {}).get("spdx_id") or ""
    if lic in ("", "NOASSERTION"):
        import base64
        text = base64.b64decode(gh("repos/%s/license" % full)["content"]).decode()
        lic = "Apache-2.0" if "Apache License" in text[:200] else "MIT" if text.startswith("MIT") else ""
    return item(registry, r["name"], r["created_at"], r["html_url"], lic, r.get("description"),
                repo=r["html_url"], kind="repository")


def upstream():
    own = {o.lower() for o in CFG["own_owners"]}
    skip = {o.lower() for o in CFG["not_upstream"]}
    seen = {}
    for account in CFG["github_accounts"]:
        for page in range(1, 11):
            d = gh("-X", "GET", "search/issues", "-f", "q=author:%s type:pr is:merged is:public" % account,
                   "-f", "per_page=100", "-f", "page=%d" % page, optional="HTTP 422")
            if d is None:
                print("note: GitHub search does not allow %s; skipped" % account)
                break
            for p in d["items"]:
                full = p["repository_url"].split("/repos/")[1]
                owner = full.split("/")[0].lower()
                if owner in own or owner in skip or full.lower() in skip:
                    continue
                # Release bumps to the winget index are publishing, not contributing.
                if full == "microsoft/winget-pkgs" and not p["title"].startswith("New package"):
                    continue
                seen[p["html_url"]] = {"repo": full, "title": p["title"], "url": p["html_url"],
                                       "merged": p["pull_request"]["merged_at"][:10]}
            if page * 100 >= d["total_count"]:
                break
    return sorted(seen.values(), key=lambda p: p["merged"], reverse=True)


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
        jobs = [pool.submit(crates, cache), pool.submit(npm), pool.submit(nuget), pool.submit(huggingface)]
        singles = [pool.submit(f, a) for f, args in (
            (pypi_one, CFG["pypi"]), (gem_one, CFG["gems"]), (pub_one, CFG["pub"]),
            (maven_one, CFG["maven"]["artifacts"]), (repo_one, CFG["repos"])) for a in args]
        prs = pool.submit(upstream)
        found = [i for j in jobs for i in j.result()] + [s.result() for s in singles]
        prs = prs.result()
    kept, excluded = [], []
    for i in found:
        reason = CFG["exclude"].get(i["name"])
        if not reason and (not i["licence"] or i["licence"].upper().startswith(("SEE LICENSE", "UNLICENSED"))):
            reason = "no open-source licence declared"
        if reason:
            excluded.append({"registry": i["registry"], "name": i["name"], "reason": reason})
            continue
        owner_path = i["url"].split("github.com/")[-1] if i["kind"] == "repository" else i["name"]
        i["family"] = family(owner_path)
        i["fork"] = i["name"].startswith(tuple(CFG["fork_prefixes"]))
        i["retired"] = i["name"].startswith(tuple(CFG["retired_prefixes"]))
        kept.append(i)
    kept.sort(key=lambda i: (i["first"], i["registry"], i["name"]))
    OUT.parent.mkdir(exist_ok=True)
    OUT.write_text(json.dumps({"as_of": dt.date.today().isoformat(), "publications": kept,
                               "upstream": prs, "excluded": excluded}, indent=1) + "\n")
    print("%d publications, %d upstream PRs, %d excluded" % (len(kept), len(prs), len(excluded)))
    for e in excluded:
        print("  excluded %(registry)s %(name)s: %(reason)s" % e)


if __name__ == "__main__":
    main()
