# setoelkahfi.com

One static page that graphs my open-source publications and lists all of them.

```bash
make data    # refresh data/publications.json from the registries and GitHub, then render
make dev     # http://localhost:8000
make check   # links resolve and every publication is listed exactly once
make deploy  # see DEPLOY.md
```

`make data` needs a signed-in `gh`. What counts, and which family each name belongs to,
is set in `scripts/curation.json`:

- Published packages with an open-source licence, a few libraries that live only on GitHub,
  and pull requests merged into projects I don't own.
- Name reservations are left out. Republished forks are marked as forks.
- npm per-platform binaries count as part of their parent package.

`index.html` is generated. Edit `src/template.html`, `assets/` or `scripts/build.py` instead.

Familjen Grotesk is under the SIL Open Font License (`assets/fonts/OFL.txt`).
