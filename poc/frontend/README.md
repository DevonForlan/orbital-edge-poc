# Frontend: Mission Replay Dashboard (Issue #5)

The dashboard is a static, offline HTML page generated from committed evidence by the read-only Python package `orbital_edge.dashboard`. There is no JavaScript build, no server and no network access.

```bash
cd poc
python -m orbital_edge.dashboard          # writes poc/frontend/dist/dashboard.html (git-ignored); open it in a browser
```

Design, data sources and tests: `design/13_DASHBOARD.md`. Wireframes: `design/06_UI_WIREFRAMES.md`. The page never computes or alters results; every value cell names its source artefact.
