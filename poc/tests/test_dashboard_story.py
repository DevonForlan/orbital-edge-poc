"""Issue #51: the TAS-facing dashboard redesign (presentation only).

The redesign must tell the story first and keep the evidence: values equal the generated artefacts, adverse results
stay visible, the page stays offline and self-contained, time bases are never combined, and the claim boundaries hold.
"""

from __future__ import annotations

import json
import re
import shutil

import pytest

from orbital_edge.dashboard import scenarios as scn
from orbital_edge.dashboard.adapter import COMPARATORS, RunView, latest_runs, load_run, load_sweep, load_timeline
from orbital_edge.dashboard.components import POLICY_NAMES, num
from orbital_edge.dashboard.render import render
from orbital_edge.dashboard.scenario_info import GROUPS, WHAT_WE_TEST, short_id
from orbital_edge.dashboard.style import CSS, DARK, LIGHT, TEXT_PAIRS
from orbital_edge.dashboard.timeline_view import DASH

from conftest import POC_ROOT
from dashboard_page import parse

ROOT = POC_ROOT.parent
TL = ROOT / "reports" / "e2e" / "S01" / "timeline.json"
SAMPLE = POC_ROOT / "tests" / "fixtures" / "e2e_timeline_sample.json"
SECTIONS = ("overview", "flow", "scenarios", "policies", "tradeoffs", "queue", "detail", "evidence")


@pytest.fixture(scope="module")
def runs():
    return [load_run(d, ROOT) for d in latest_runs(ROOT / "reports" / "runs")]


@pytest.fixture(scope="module")
def sweep():
    return load_sweep(ROOT / "reports" / "phase5", ROOT)


@pytest.fixture(scope="module")
def tv():
    return load_timeline(TL, ROOT)


@pytest.fixture(scope="module")
def html(runs, sweep, tv):
    return render(runs, sweep, generated_from="test", timeline=tv)


@pytest.fixture(scope="module")
def page(html):
    return parse(html)


def cell(page, key):
    return page.cells[key][0]


# ------------------------------------------------------------------ story structure


def test_reading_order_is_story_first_and_evidence_last(html):
    pos = [html.index(f'<section class="block" id="{s}"') for s in SECTIONS]
    assert pos == sorted(pos)
    assert html.count("<h1") == 1
    assert "Post-detection orchestration" in html[: html.index('id="overview"')]
    for title in ("Executive Overview", "End-to-End Flow", "Scenario Results", "Policy Comparison",
                  "Trade-offs and Limitations", "Event Queue", "Event Detail / Lifecycle", "Technical Evidence"):
        assert f">{title}</h2>" in html, title


def test_overview_numbers_are_the_generated_values_of_the_active_replay(page, tv):
    t = tv.timeline
    m = tv.run_manifest
    assert m is not None                                   # the committed manifest names this exact timeline file
    assert cell(page, "kpi:events") == str(t.counts["events"])
    assert cell(page, "kpi:acknowledged") == str(t.counts["acknowledged"])
    assert cell(page, "kpi:downlinked") == str(m["counts"]["space"]["downlinked"])
    assert cell(page, "kpi:deliveries") == str(m["counts"]["ground"]["by_status"]["delivered"])
    assert m["audit"]["valid"] is True and "valid" in cell(page, "kpi:audit")
    kpis = " ".join(v[0] for k, v in page.cells.items() if k.startswith("kpi:"))
    assert "%" not in kpis                                 # no invented percentage such as "100% completion"


def test_run_manifest_is_used_only_when_it_names_this_timeline(tmp_path, runs, sweep):
    only = tmp_path / "timeline.json"
    shutil.copy(TL, only)
    tv_alone = load_timeline(only, tmp_path)
    assert tv_alone.run_manifest is None and "no run manifest" in tv_alone.manifest_note
    html = render(runs, sweep, generated_from="test", timeline=tv_alone)
    assert "kpi:audit" not in html and "Run manifest not shown" in html and "kpi:events" in html

    shutil.copy(TL.with_name("manifest.json"), tmp_path / "manifest.json")
    assert load_timeline(only, tmp_path).run_manifest is not None
    shutil.copy(TL, only)                                                      # same bytes: still matches
    assert load_timeline(only, tmp_path).run_manifest is not None
    doc = json.loads(TL.read_text(encoding="utf-8"))
    only.write_bytes(json.dumps(doc, indent=2).encode("utf-8"))                # other bytes: ignored
    stale = load_timeline(only, tmp_path)
    assert stale.run_manifest is None and "does not record the sha256" in stale.manifest_note


def test_every_scenario_has_a_card_with_title_test_and_the_source_values(runs, html, page):
    assert len(runs) == 10
    assert html.count('<article class="card scn"') == len(runs)
    grouped = [i for _, _, ids in GROUPS for i in ids]
    assert sorted(grouped) == sorted(short_id(r.manifest["scenario_id"]) for r in runs)   # each scenario in one group
    assert [html.index(f'<h3>{t}</h3>') for t, _, _ in GROUPS] == sorted(html.index(f'<h3>{t}</h3>') for t, _, _ in GROUPS)
    for r in runs:
        sh, rid = short_id(r.manifest["scenario_id"]), r.manifest["run_id"]
        assert f'id="scn-{sh}"' in html
        assert r.manifest["title"] in html and WHAT_WE_TEST[sh] in html
        shown = 0
        for key, (text, _) in page.cells.items():
            if key.startswith(f"card:{rid}:"):
                _, _, pol, label = key.split(":", 3)
                assert text == dict(r.rows)[label][pol], key
                shown += 1
        assert shown >= 3 * len(r.policies) - 3 * (len(r.policies) - 3)                 # >= 3 metrics x 3 core policies
        assert r.hypothesis and r.hypothesis in html                                    # hypothesis as written, expandable


def test_hypothesis_comes_from_the_committed_scenario_file(runs):
    r = next(x for x in runs if short_id(x.manifest["scenario_id"]) == "S02")
    f = ROOT / "poc" / "scenarios" / "S02_congestion.json"
    assert r.hypothesis == json.loads(f.read_text(encoding="utf-8"))["hypothesis"]
    assert r.scenario_path == "poc/scenarios/S02_congestion.json"


# ------------------------------------------------------------------ policy comparison


def test_charts_show_source_values_with_zero_based_bars(runs, page, html):
    r = next(x for x in runs if short_id(x.manifest["scenario_id"]) == "S02")
    rid, rows = r.manifest["run_id"], dict(r.rows)
    accepted = r.manifest["events_accepted"]
    bars = re.findall(r'<span class="bar-fill p-(\w+)" style="width:([\d.]+)%"></span></span>'
                      r'<span class="bar-value" data-src="chart:([^"]+)">([^<]*)</span>', html)
    mine = [(pol, float(w), key, val) for pol, w, key, val in bars if key.startswith(rid + ":")]
    assert mine
    for pol, width, key, val in mine:
        label = key.split(":", 1)[1].rsplit(":", 1)[0]
        assert val == rows[label][pol] and cell(page, f"chart:{key}") == val
        v = num(val)
        if label.endswith("SLA met rate"):
            assert width == pytest.approx(100 * v, abs=0.06)                    # full bar = 1.000
        elif label == "Delivered events":
            assert width == pytest.approx(100 * v / accepted, abs=0.06)         # full bar = all accepted events
        else:
            top = max(num(rows[label][p]) for p in r.policies)
            assert width == pytest.approx(100 * v / top, abs=0.06)              # full bar = largest value shown
    assert {m[2].split(":", 1)[1].rsplit(":", 1)[0] for m in mine} >= {
        "Overall SLA met rate", "Critical SLA met rate", "Delivered events", "Lowest level never transmitted",
        "Max backlog (events)"}
    for text in ("Bars start at 0; a full bar is 1.000.", f"a full bar is all {accepted} accepted events"):
        assert text in html


def test_policies_are_named_defined_and_not_distinguished_by_colour_alone(html):
    for name in POLICY_NAMES.values():
        assert name in html
    assert "arrival order only" in html and "strict priority level, then arrival" in html
    assert 'class="sw p-edf"' in html and ".sw.p-edf{background:transparent;border:2px dashed" in CSS   # pattern + label
    assert html.count("▲ best") >= 5                                                            # symbol + word


# ------------------------------------------------------------------ trade-offs


def _run(rows, policies=("fifo", "priority_only", "orbital_edge")):
    return RunView({"run_id": "run-x", "scenario_id": "S99_x", "title": "x", "disclaimer": "d", "policies": list(policies)},
                   list(policies), [(k, dict(zip(policies, v))) for k, v in rows.items()])


def test_direction_rules_for_better_worse_equal_and_mixed():
    r = _run({"Overall SLA met rate": ("0.100", "0.200", "0.300"),       # higher is better -> better than both
              "Max backlog (events)": ("10", "20", "30"),                  # lower is better -> worse than both
              "Lowest level never transmitted": ("5", "50", "20"),         # better than priority-only, worse than FIFO
              "Delivered events": ("7", "7", "7"),                         # equal
              "Critical SLA met rate": ("n/a", "n/a", "n/a")})             # not comparable
    kinds = {lab: scn._compare(r, lab) for lab in ("Overall SLA met rate", "Max backlog (events)",
                                                  "Lowest level never transmitted", "Delivered events",
                                                  "Critical SLA met rate")}
    assert kinds["Overall SLA met rate"][0] == "plus" and "better than FIFO and Priority-only" in kinds["Overall SLA met rate"][1]
    assert kinds["Max backlog (events)"][0] == "minus" and "worse than FIFO and Priority-only" in kinds["Max backlog (events)"][1]
    assert kinds["Lowest level never transmitted"][0] == "mixed"
    assert kinds["Delivered events"][0] == "eq"
    assert kinds["Critical SLA met rate"] is None
    assert scn._compare(r, "Link utilization") is None and scn._compare(r, "Provenance completeness") is None


def test_trade_offs_keep_the_adverse_results_visible(html, runs, sweep, page):
    s02 = html[html.index('id="tr-S02"'):]
    s02 = s02[: s02.index("</article>")]
    assert "Delivered events</b>: worse than FIFO and Priority-only" in s02 and "Orbital Edge 881" in s02 and "FIFO 888" in s02
    assert "Max backlog (events)</b>: worse than FIFO and Priority-only" in s02
    assert "Overall SLA met rate</b>: better than FIFO and Priority-only" in s02
    assert "Critical p95 queue wait (s)</b>: better than FIFO, worse than Priority-only" in s02
    assert html.count('class="card tradeoff"') == len(runs)
    rows = json.loads((ROOT / "reports" / "phase5" / "paired_comparisons.json").read_text(encoding="utf-8"))["rows"]
    worse = [r for r in rows if r["subject"] == "orbital_edge" and r["comparator"] in COMPARATORS and r["label"] == "worse"]
    assert worse and len([k for k in page.cells if k.startswith("adverse:")]) == len(worse) == len(sweep.adverse)
    assert "tolerances" in html and "flags any difference" in html


# ------------------------------------------------------------------ evidence scope and claim boundaries


def test_evidence_scope_and_traceability_are_present(html):
    for cls in ("CONTROLLED_ASSUMPTION", "MEASURED_SIMULATION_RESULT", "LOCAL_MEASUREMENT", "PUBLIC_DATA_REPLAY",
                "TAS_INPUT_REQUIRED"):
        assert cls in html
    scope = html[html.index('class="scope"'): html.index("</aside>")]
    assert "Not performed" in scope and "Controlled simulation" in scope and "Local loopback measurement" in scope
    ev = html[html.index('id="evidence"'):]
    for needle in ("sha256", "Input fingerprint", "run fingerprint", "e2e-timeline/1.0", "Event Object 0.1.0",
                   "reports/runs/", "paired_comparisons.json", "reports/e2e/S01/timeline.json"):
        assert needle in ev, needle


def test_forbidden_claims_never_appear(html):
    low = html.lower()
    for phrase in ("flight validated", "flight proven", "flight tested", "onboard proven", "mission validated",
                   "tas validated", "tas tested", "production ready", "operational readiness", "real satellite latency",
                   "real mission sla", "guaranteed delivery", "exactly-once delivery"):
        assert phrase not in low, phrase
    assert "not tas-validated" in low and "not a mission, flight or tas result" in low


def test_no_cross_basis_duration_on_the_real_timeline(page, html):
    assert not [k for k in page.cells if k.startswith("tl:") and k.endswith("_s")
                and k.split(":", 2)[2] not in ("space.availability_to_delivery_s", "ground.enqueue_to_workflow_s",
                                               "ground.workflow_to_ack_s", "sla_target_s")]
    low = html.lower().replace("no end-to-end latency", "")
    for phrase in ("end-to-end latency", "space-to-ground", "detection-to-workflow", "total latency", "end_to_end"):
        assert phrase not in low, phrase
    assert "Ordering check only" in html


def test_page_is_offline_self_contained_and_read_only(html, page):
    low = html.lower()
    for bad in ("http://", "https://", "<script", " src=", "@import", "url(", "<link", "<img", "<iframe", "<form", "<input",
                "<button", "onclick", "fetch("):
        assert bad not in low, bad
    assert all(h.startswith("#") for h in page.links) and len(page.links) > 150
    assert not page.duplicates, page.duplicates[:3]


# ------------------------------------------------------------------ accessibility and structure


def test_semantic_structure(html, page):
    assert html.startswith("<!doctype html><html lang=en>") and "<title>" in html
    levels = [lv for lv, _ in page.headings]
    assert levels[0] == 1 and levels.count(1) == 1
    assert all(b - a <= 1 for a, b in zip(levels, levels[1:])), "heading levels must not skip"
    assert 'class="skip" href="#main"' in html and 'id="main"' in html and '<nav class="topnav" aria-label="Sections">' in html
    assert page.labelledby and all(ref in page.ids for ref in page.labelledby)
    assert all(t["th"] >= 1 for t in page.tables)                      # every table has header cells
    assert all(f'href="#{s}"' in html for s in ("overview", "flow", "scenarios", "policies", "tradeoffs", "queue", "evidence"))
    assert "prefers-reduced-motion" in CSS and ":focus-visible" in CSS


def test_status_markers_carry_a_symbol_and_a_word_not_only_a_colour(html):
    marks = re.findall(r'<span class="st (\w+)"><i aria-hidden="true">(.*?)</i><span[^>]*>(.*?)</span></span>', html)
    assert len(marks) > 500
    for kind, symbol, word in marks:
        assert kind in ("ok", "bad", "open", "warn") and symbol.strip() and word.strip(), (kind, symbol, word)


def _lum(hexcolor: str) -> float:
    c = [int(hexcolor[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    c = [x / 12.92 if x <= 0.03928 else ((x + 0.055) / 1.055) ** 2.4 for x in c]
    return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]


def _ratio(a: str, b: str) -> float:
    la, lb = sorted((_lum(a), _lum(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


@pytest.mark.parametrize("theme,tokens", [("dark", DARK), ("print", LIGHT)])
def test_text_colour_pairs_meet_wcag_aa(theme, tokens):
    for fg, bg in TEXT_PAIRS:
        assert _ratio(tokens[fg], tokens[bg]) >= 4.5, (theme, fg, bg, round(_ratio(tokens[fg], tokens[bg]), 2))


def test_chart_fills_are_distinguishable_from_their_track():
    for p in ("p-fifo", "p-priority_only", "p-orbital_edge", "p-edf"):
        assert _ratio(DARK[p], DARK["surface-2"]) >= 3.0, p                 # non-text contrast (WCAG 1.4.11)
    assert ":root{color-scheme:dark;" in CSS and "@media print" in CSS


# ------------------------------------------------------------------ queue and lifecycle integrity


def test_queue_and_lifecycle_cover_every_event_of_the_real_timeline(page, tv):
    n = len(tv.events)
    queue = [k for k in page.cells if k.startswith("queue:") and k.endswith(":event_id")]
    assert len(queue) == n == 150
    for ev in tv.events:
        e = ev.event_id
        steps = {k.rsplit(":", 1)[1]: v[0] for k, v in page.cells.items() if k.startswith(f"lc:{e}:")}
        assert steps == {"detection": "recorded", "prioritised": f"level {ev.priority_level}", "queued": "queued",
                         "downlinked": "downlinked", "ground": "delivered", "workflow": "entered",
                         "acknowledged": "acknowledged"}, e


def test_lifecycle_states_follow_the_documented_rules_for_failures_too():
    tv = load_timeline(SAMPLE, ROOT)
    html = render([], None, generated_from="test", timeline=tv)
    p = parse(html)
    seen = set()
    for ev in tv.events:
        e = ev.event_id
        words = {k.rsplit(":", 1)[1]: v[0] for k, v in p.cells.items() if k.startswith(f"lc:{e}:")}
        sp, g = ev.space.simulator_status, ev.ground
        assert words["downlinked"] == ("downlinked" if sp == "delivered" else sp.replace("_", " "))
        assert words["queued"] == ("queued" if ev.space.queue_entry_time else "not reached")
        if g is None:
            assert (words["ground"], words["workflow"], words["acknowledged"]) == ("not reached",) * 3
        else:
            assert words["workflow"] == ("entered" if g.workflow_entry_time else
                                         "not entered" if ev.outcome in ("failed", "dead_letter") else "pending")
            assert words["acknowledged"] == ("acknowledged" if g.acknowledgment_time else
                                             "awaiting ack" if g.workflow_entry_time else "not reached")
            seen.add(ev.outcome)
    assert {"failed", "dead_letter", "acknowledged"} <= seen                     # failure states are exercised
    assert "(redriven)" in html and DASH in html


def test_event_detail_is_css_only_master_detail(html):
    assert ".detail-list .ev{display:none}.detail-list .ev:target{display:block}" in CSS
    assert ".detail-list:not(:has(:target)) .ev:first-child{display:block}" in CSS
    assert html.count('class="card ev"') == 150 and html.count('<details class="tech">') == 150
    assert "back to Event Queue" in html
