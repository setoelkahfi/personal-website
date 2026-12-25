# setoelkahfi.com

A static site about my open-source packages:

- `/` download lines for selected projects (`projects` in `scripts/curation.json`), forks left out
- `/all/` every package by registry, with download totals
- `/about/` and `/contact/`

```bash
make data    # refresh data/publications.json from the registries and GitHub, then render
make dev     # http://localhost:8000
make check   # links resolve and every package is in the graphs it belongs to
make deploy  # see DEPLOY.md
```

`make data` needs a signed-in `gh`. What counts, and which family each name belongs to,
is set in `scripts/curation.json`:

- Published packages with an open-source licence, plus a few libraries that live only on GitHub.
- Name reservations are left out. Republished forks are drawn hollow.
- GitHub Releases counts every asset download except checksum and signature files. Swift packages
  are the ones listed on the Swift Package Index.
- Homebrew formulae and Scoop manifests in our own taps and buckets, and entries in the ACP Registry,
  are dated by their first commit. MCP Registry servers are dated by their earliest version. None of
  these four adds a download count.
- npm per-platform binaries count as part of their parent package, and their downloads are not counted.
- Daily download lines come from crates.io, npm and PyPI (without mirrors). PyPI totals cover the
  180 days pypistats.org keeps, and pub.dev the last 30. Maven, Swift and GitHub publish none.

The `index.html` files are generated. Edit `src/` (`template.html` is the shared layout),
`assets/` or `scripts/build.py` instead.

Familjen Grotesk is under the SIL Open Font License (`assets/fonts/OFL.txt`).

The code is under the Apache License 2.0 (`LICENSE`).
