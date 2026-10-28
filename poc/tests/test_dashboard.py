"""Issue #5: read-only dashboard over committed evidence. No network, no metric computation."""

from __future__ import annotations

import json
import shutil
from html.parser import HTMLParser

import pytest

from orbital_edge.dashboard.__main__ import main as build
from orbital_edge.dashboard.adapter import COMPARATORS, EvidenceError, latest_runs, load_run, load_sweep
from orbital_edge.dashboard.render import DISCLAIMER, render
from orbital_edge.experiments.report import _fmt

from conftest import POC_ROOT

ROOT = POC_ROOT.parent
S02 = ROOT / "reports" / "runs" / "S02_congestion" / "run-16c70a5f25de"
PHASE5 = ROOT / "reports" / "phase5"


class Cells(HTMLParser):
    """Collect ``data-src`` -> displayed text."""

    def __init__(self):
        super().__init__()
        self.cells, self._src, self._buf = {}, None, []

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if "data-src" in a:
            self._src, self._buf = a["data-src"], []

    def handle_data(self, data):
        if self._src is not None:
            self._buf.append(data)

    def handle_endtag(self, tag):
        if self._src is not None and tag in ("td", "dd", "div"):
            self.cells[self._src] = "".join(self._buf)
            self._src = None


def cells(html: str) -> dict:
    p = Cells()
    p.feed(html)
    return p.cells


def comparison_md(run_dir) -> tuple[list[str], dict[str, list[str]]]:
    lines = [ln for ln in (run_dir / "comparison.md").read_text(encoding="utf-8").splitlines() if ln.startswith("| ")]
    pols = [c.strip() for c in lines[0].strip("|").split("|")][1:]
    rows = {}
    for ln in lines[1:]:
        parts = [c.strip() for c in ln.strip("|").split("|")]
        rows[parts[0]] = parts[1:]
    return pols, rows


@pytest.fixture(scope="module")
def page():
    runs = [load_run(S02, ROOT)]
    sweep = load_sweep(PHASE5, ROOT)
    return runs, sweep, render(runs, sweep, generated_from="test")


def test_run_table_equals_the_generated_comparison_report(page):
    runs, _, html = page
    pols, md = comparison_md(S02)
    assert runs[0].policies == pols
    shown = cells(html)
    rid = runs[0].manifest["run_id"]
    for label, values in md.items():
        for p, v in zip(pols, values):
            assert shown[f"run:{rid}:{p}:{label}"] == v, (label, p)


def test_sweep_cells_and_adverse_findings_equal_paired_comparisons(page):
    _, sweep, html = page
    shown = cells(html)
    rows = json.loads((PHASE5 / "paired_comparisons.json").read_text(encoding="utf-8"))["rows"]
    checked = 0
    for r in rows:
        if r["subject"] != "orbital_edge" or r["comparator"] not in COMPARATORS:
            continue
        key = f'phase5:{r["cell_id"]}:{r["metric"]}:{r["comparator"]}'
        if key in shown:
            assert shown[key] == f'{r["label"]} ({_fmt(r["median_delta"])})'
            checked += 1
    assert checked > 100
    worse = [r for r in rows if r["subject"] == "orbital_edge" and r["comparator"] in COMPARATORS
             and r["label"] == "worse"]
    assert worse and len(sweep.adverse) == len(worse)
    for r in worse:
        assert shown[f'adverse:{r["cell_id"]}:{r["metric"]}:{r["comparator"]}'] == _fmt(r["median_delta"])
    # The known L2 trade-off under overload is visible, not hidden.
    assert "phase5:O_load_overload:sla_L2:priority_only" in shown
    assert shown["phase5:O_load_overload:sla_L2:priority_only"].startswith("worse")


def test_disclaimer_and_evidence_labels_on_every_view(page):
    _, _, html = page
    assert cells(html)["disclaimer"] == DISCLAIMER
    for marker in ('id="replay"', 'id="baseline"', 'id="adverse"', 'id="pending"'):
        assert marker in html
    assert html.count("class=badge>simulated</span>") >= 2
    assert "not a mission result" in html and "TAS" in DISCLAIMER


def test_page_is_offline_and_static(page):
    _, _, html = page
    low = html.lower()
    assert "http://" not in low and "https://" not in low
    assert "<script" not in low and " src=" not in low and "@import" not in low and "url(" not in low


def test_values_come_from_the_artefact_not_from_recomputation(tmp_path):
    """Edit a generated value in a copy: the page shows the edited value exactly."""
    root = tmp_path
    run = root / "reports" / "runs" / "S02_congestion" / S02.name
    shutil.copytree(S02, run)
    met = json.loads((run / "metrics.json").read_text(encoding="utf-8"))
    met["orbital_edge"]["metrics"]["delivered_events"] = 12345
    (run / "metrics.json").write_text(json.dumps(met), encoding="utf-8")
    view = load_run(run, root)
    shown = cells(render([view], None, generated_from="test"))
    assert shown[f"run:{view.manifest['run_id']}:orbital_edge:Delivered events"] == "12345"
    assert view.sources[1].path == f"reports/runs/S02_congestion/{S02.name}/metrics.json"


def test_missing_or_wrong_artefacts_fail_clearly(tmp_path):
    (tmp_path / "manifest.json").write_text("{}", encoding="utf-8")
    with pytest.raises(EvidenceError, match="missing generated artefact: metrics.json"):
        load_run(tmp_path, tmp_path)
    p5 = tmp_path / "p5"
    p5.mkdir()
    (p5 / "sweep_manifest.json").write_text("{}", encoding="utf-8")
    (p5 / "paired_comparisons.json").write_text('{"schema_version": "other", "rows": []}', encoding="utf-8")
    with pytest.raises(EvidenceError, match="phase5-results/1.0"):
        load_sweep(p5, tmp_path)


def test_latest_runs_picks_one_committed_run_per_scenario():
    dirs = latest_runs(ROOT / "reports" / "runs")
    names = [d.parent.name for d in dirs]
    assert len(names) == len(set(names)) and "S02_congestion" in names and "S10_public_dataset_replay" in names
    assert next(d for d in dirs if d.parent.name == "S02_congestion").name == S02.name  # 4 policies incl. edf


def test_cli_builds_the_page_for_all_committed_runs(tmp_path):
    out = tmp_path / "dash.html"
    assert build(["--out", str(out)]) == 0
    html = out.read_text(encoding="utf-8")
    assert html.startswith("<!doctype html>") and html.count("<h3>S") >= 10   # one card per scenario
    assert "S10_public_dataset_replay" in html and "public" in html
