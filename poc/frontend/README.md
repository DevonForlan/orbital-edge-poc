# Frontend: the Orbital Edge dashboard (Issues #5 and #51)

The dashboard is a static, offline, self-contained HTML page generated from committed evidence by the read-only Python package `orbital_edge.dashboard`. It tells the story first (Executive Overview, End-to-End Flow, Scenario Results, Policy Comparison, Trade-offs and Limitations, Event Queue, Event Detail / Lifecycle) and keeps the technical evidence one level lower (Technical Evidence). There is no JavaScript, no build step, no server and no network access.

```bash
cd poc
python -m orbital_edge.dashboard          # writes poc/frontend/dist/dashboard.html (git-ignored); open it in a browser
python -m orbital_edge.dashboard --timeline ../reports/e2e/S01/timeline.json         # adds Event Queue and Event Detail / Lifecycle
python -m orbital_edge.dashboard --timeline tests/fixtures/e2e_timeline_sample.json   # 7 events incl. failure, dead letter, redrive
```

`--timeline` takes one `e2e-timeline/1.0` JSON file (validated before rendering). The simulated space hop and the wall-clock ground hop are shown in separate panels; no cross-basis duration is shown.

Design, data sources and tests: `design/13_DASHBOARD.md`. Wireframes: `design/06_UI_WIREFRAMES.md`. The page never computes or alters results; every value cell names its source artefact.
