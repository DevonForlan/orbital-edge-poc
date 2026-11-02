"""Issue #5 Screens 2 (Event Queue) and 3 (Event Detail / Workflow) from ``e2e-timeline/1.0``.

The fixture ``fixtures/e2e_timeline_sample.json`` is a small contract-valid timeline: the space
sections come from the deterministic simulator (S02), the ground sections from a delivery store
filled at fixed wall-clock times (``fixtures/make_e2e_timeline_sample.py``).
"""

from __future__ import annotations

import copy
import importlib.util
import json
import re
from html.parser import HTMLParser

import pytest

from orbital_edge.bridge.timeline import FORBIDDEN_KEY_PARTS, validate_timeline
from orbital_edge.dashboard.__main__ import main as build
from orbital_edge.dashboard.adapter import EvidenceError, load_timeline, queue_order
from orbital_edge.dashboard.render import render
from orbital_edge.dashboard.timeline_view import NOT_IN_TIMELINE

from conftest import POC_ROOT

ROOT = POC_ROOT.parent
FIXTURES = POC_ROOT / "tests" / "fixtures"
SAMPLE = FIXTURES / "e2e_timeline_sample.json"
VOID = {"meta", "br", "hr", "img", "input", "link"}


class Page(HTMLParser):
    """``data-src`` -> (text, basis of the enclosing panel or None); also every ``id`` and in-page link."""

    def __init__(self):
        super().__init__()
        self.cells, self.ids, self.links = {}, set(), []
        self._stack = []   # (tag, data-src or None, basis or None)
        self._open = []    # [src, depth, buf, basis]

    def _basis(self):
        return next((b for _, _, b in reversed(self._stack) if b), None)

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if "id" in a:
            self.ids.add(a["id"])
        if tag == "a" and "href" in a:
            self.links.append(a["href"])
        if tag in VOID:
            return
        self._stack.append((tag, a.get("data-src"), a.get("data-basis")))
        if "data-src" in a:
            self._open.append([a["data-src"], len(self._stack), [], self._basis()])

    def handle_data(self, data):
        for o in self._open:
            o[2].append(data)

    def handle_endtag(self, tag):
        if tag in VOID or not self._stack:
            return
        depth = len(self._stack)
        self._stack.pop()
        if self._open and self._open[-1][1] == depth:
            src, _, buf, basis = self._open.pop()
            assert src not in self.cells, f"duplicate data-src {src}"
            self.cells[src] = ("".join(buf), basis)


def parse(html: str) -> Page:
    p = Page()
    p.feed(html)
    return p


def shown(v) -> str:
    if v is None:
        return "—"
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, (dict, list)):
        return json.dumps(v, sort_keys=True)
    return str(v)


def resolve(doc: dict, path: str):
    node = doc
    for part in re.findall(r"[^.\[\]]+|\[\d+\]", path):
        node = node[int(part[1:-1])] if part.startswith("[") else node[part]
    return node


@pytest.fixture(scope="module")
def doc():
    return json.loads(SAMPLE.read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def page(doc):
    tv = load_timeline(SAMPLE, ROOT)
    html = render([], None, generated_from="test", timeline=tv)
    return tv, html, parse(html)


def test_fixture_is_contract_valid_and_covers_the_outcomes(doc):
    t = validate_timeline(copy.deepcopy(doc))
    outcomes = {e.outcome for e in t.events}
    assert {"not_downlinked", "downlinked", "delivered_to_workflow", "acknowledged", "failed", "dead_letter"} <= outcomes
    ds = [d for e in t.events if e.ground for d in e.ground.deliveries]
    assert any(len(d.attempts) > 1 for d in ds)                  # retry
    assert any(d.redrives for d in ds)                           # redrive
    assert any(d.breaker_deferrals and d.half_open_probes for d in ds)
    assert len({e.priority_level for e in t.events}) >= 3


def test_fixture_is_reproducible_from_its_generator(doc):
    spec = importlib.util.spec_from_file_location("make_sample", FIXTURES / "make_e2e_timeline_sample.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    assert mod.build() == doc


def test_every_event_appears_once_in_the_queue_in_deterministic_order(page, doc):
    tv, html, p = page
    ids = [e["event_id"] for e in doc["events"]]
    queue = [k.split(":")[1] for k in p.cells if k.startswith("queue:") and k.endswith(":event_id")]
    assert sorted(queue) == sorted(ids) and len(queue) == len(ids)
    expected = [e.event_id for e in sorted(tv.timeline.events, key=queue_order)]
    assert queue == expected
    levels = [next(e["priority_level"] for e in doc["events"] if e["event_id"] == q) for q in queue]
    assert levels == sorted(levels)
    for eid in ids:   # in-page link to the detail section, which exists
        assert f"#ev-{eid}" in p.links and f"ev-{eid}" in p.ids


GROUND_WORD = {"delivered": "delivered", "failed": "failed", "dead_letter": "dead letter", "pending": "pending",
               "in_flight": "in flight"}


def expected_states(e):
    """(space, ground, workflow, ack) words of the queue, derived from the fixture document by the documented rules."""
    sp = e["space"]["simulator_status"]
    space = "downlinked" if sp == "delivered" else sp.replace("_", " ")
    g = e["ground"]
    if g is None:
        return space, "—", "—", "—"
    sts = [d["status"] for d in g["deliveries"]]
    redriven = " (redriven)" if any(d["redrives"] for d in g["deliveries"]) else ""
    uniq = sorted(set(sts))
    ground = (GROUND_WORD[uniq[0]] if len(uniq) == 1
              else ", ".join(f"{sts.count(u)} {GROUND_WORD[u]}" for u in uniq)) + redriven
    wf = ("entered" if g["workflow_entry_time"] else
          "not entered" if e["outcome"] in ("failed", "dead_letter") else "pending")
    ack = ("acknowledged" if g["acknowledgment_time"] else "awaiting ack" if g["workflow_entry_time"] else "—")
    return space, ground, wf, ack


def test_queue_has_six_simple_columns_with_the_documented_states(page, doc):
    _, html, p = page
    head = re.search(r"<thead><tr>(.*?)</tr></thead>", html[html.index('id="queue"'):], re.S).group(1)
    assert re.findall(r"<th[^>]*>(.*?)</th>", head) == ["Event ID", "Priority", "Space outcome", "Ground delivery",
                                                         "Workflow", "Ack"]
    for e in doc["events"]:
        eid = e["event_id"]
        c = {k.split(":", 2)[2]: v[0] for k, v in p.cells.items() if k.startswith(f"queue:{eid}:")}
        assert set(c) == {"event_id", "priority", "space_outcome", "ground_delivery", "workflow", "ack"}
        assert c["event_id"] == eid and c["priority"] == f'{e["priority_level"]} {e["priority_label"]}'
        assert (c["space_outcome"], c["ground_delivery"], c["workflow"], c["ack"]) == expected_states(e), eid


def test_detail_values_equal_the_fixture(page, doc):
    _, _, p = page
    by = {e["event_id"]: e for e in doc["events"]}
    checked = 0
    for src, (text, _) in p.cells.items():
        if not src.startswith("tl:") or src.endswith(":ordering"):
            continue
        _, eid, path = src.split(":", 2)
        assert text == shown(resolve(by[eid], path)), src
        checked += 1
    assert checked > 150
    # Every space field and every attempt of every delivery is shown.
    for eid, e in by.items():
        for k in ("availability_time", "sla_deadline", "delivery_completion_time", "availability_to_delivery_s"):
            assert f"tl:{eid}:space.{k}" in p.cells
        for i, d in enumerate((e["ground"] or {}).get("deliveries", [])):
            for j, _ in enumerate(d["attempts"]):
                assert f"tl:{eid}:ground.deliveries[{i}].attempts[{j}].http_status" in p.cells
            for j, _ in enumerate(d["redrives"]):
                assert f"tl:{eid}:ground.deliveries[{i}].redrives[{j}].redrive_id" in p.cells


def test_basis_panels_are_separated_and_labelled(page, doc):
    _, html, p = page
    n = len(doc["events"])
    assert html.count('data-basis="simulated"') == n and html.count('data-basis="wall_clock"') == n
    labels = re.findall(r'class="?basis"?>basis: (?:<span[^>]*>)?(\w+)', html)
    assert labels.count("simulated") == n and labels.count("wall_clock") == n
    for src, (_, basis) in p.cells.items():
        if not src.startswith("tl:"):
            continue
        path = src.split(":", 2)[2]
        if path.startswith("space.") and path != "space.evidence":
            assert basis == "simulated", src
        elif path.startswith("ground.") and path != "ground.evidence":
            assert basis == "wall_clock", src
        else:
            assert basis is None, src   # detection, priority, ordering, evidence: outside both panels


def test_no_cross_basis_duration_is_displayed(page, doc):
    _, html, p = page
    low = html.lower()
    for part in FORBIDDEN_KEY_PARTS:
        assert part not in low
    # The page has a section called "End-to-end flow"; what must never appear is a combined latency or duration.
    claims = low.replace("no end-to-end latency", "")     # the limitations list states that none exists
    for phrase in ("end-to-end latency", "end-to-end duration", "end-to-end delay", "space-to-ground", "detection-to-workflow",
                   "total latency"):
        assert phrase not in claims, phrase
    # The only duration values on the page are the timeline's own single-basis fields.
    durations = {src.split(":", 2)[2] for src in p.cells if src.startswith("tl:") and src.endswith("_s")}
    assert durations <= {"space.availability_to_delivery_s", "ground.enqueue_to_workflow_s",
                         "ground.workflow_to_ack_s", "sla_target_s"}
    for e in doc["events"]:
        result = p.cells[f'tl:{e["event_id"]}:ordering'][0]
        assert result == ("holds (enforced by validate_timeline)" if e["ground"] else
                          "not applicable (no ground section)")


def test_items_missing_from_the_contract_are_marked(page, doc):
    _, html, _ = page
    assert html.count(NOT_IN_TIMELINE) >= 2 * len(doc["events"])
    for what in ("Detection payload", "Priority reasons", "Audit entry contents", "Breaker state"):
        assert what in html


def test_timeline_page_is_offline_and_static(page):
    _, html, _ = page
    low = html.lower()
    assert "http://" not in low and "https://" not in low
    assert "<script" not in low and " src=" not in low and "@import" not in low and "url(" not in low
    assert all(h.startswith("#") for h in parse(html).links)


def test_values_come_from_the_timeline_not_from_recomputation(tmp_path, doc):
    d = copy.deepcopy(doc)
    e = next(x for x in d["events"] if x["ground"] and x["ground"]["workflow_to_ack_s"] is not None)
    e["ground"]["workflow_to_ack_s"] = 999.25        # inconsistent with the times, still contract-valid
    e["space"]["availability_to_delivery_s"] = 4242.5
    f = tmp_path / "t.json"
    f.write_text(json.dumps(d), encoding="utf-8")
    p = parse(render([], None, generated_from="test", timeline=load_timeline(f, tmp_path)))
    assert p.cells[f'tl:{e["event_id"]}:ground.workflow_to_ack_s'][0] == "999.25"
    assert p.cells[f'tl:{e["event_id"]}:space.availability_to_delivery_s'][0] == "4242.5"


@pytest.mark.parametrize("mutate, message", [
    (lambda d: d["events"][0].__setitem__("space_to_ground_latency_s", 1.0), "cross-basis"),
    (lambda d: d.__setitem__("schema_version", "e2e-timeline/0.9"), "not a valid e2e-timeline"),
    (lambda d: d["counts"].__setitem__("events", 1), "counts.events"),
    (lambda d: d["events"].append(copy.deepcopy(d["events"][0])), "duplicate event"),
])
def test_invalid_timeline_raises(tmp_path, doc, mutate, message):
    d = copy.deepcopy(doc)
    mutate(d)
    f = tmp_path / "bad.json"
    f.write_text(json.dumps(d), encoding="utf-8")
    with pytest.raises(EvidenceError, match=message):
        load_timeline(f, tmp_path)


def test_missing_or_malformed_timeline_file_raises(tmp_path):
    with pytest.raises(EvidenceError, match="missing generated artefact"):
        load_timeline(tmp_path / "nope.json", tmp_path)
    (tmp_path / "x.json").write_text("{not json", encoding="utf-8")
    with pytest.raises(EvidenceError, match="not valid JSON"):
        load_timeline(tmp_path / "x.json", tmp_path)


def test_source_is_repo_relative_and_never_an_absolute_path(page, tmp_path, doc):
    tv, _, _ = page
    assert tv.sources[0].path == "poc/tests/fixtures/e2e_timeline_sample.json"
    f = tmp_path / "outside.json"
    f.write_text(json.dumps(doc), encoding="utf-8")
    assert load_timeline(f, ROOT).sources[0].path == "outside.json"


def test_cli_without_timeline_is_unchanged_and_with_timeline_adds_screens(tmp_path):
    a, b = tmp_path / "a.html", tmp_path / "b.html"
    assert build(["--out", str(a), "--scenario", "S02_congestion"]) == 0
    html_a = a.read_text(encoding="utf-8")
    assert 'id="pending"' in html_a and 'id="queue"' not in html_a and "data-basis" not in html_a
    assert build(["--out", str(b), "--scenario", "S02_congestion", "--timeline", str(SAMPLE)]) == 0
    html_b = b.read_text(encoding="utf-8")
    assert 'id="queue"' in html_b and 'id="detail"' in html_b and 'id="pending"' not in html_b
    for section in ("overview", "flow", "scenarios", "policies", "tradeoffs", "evidence", "adverse"):
        assert f'id="{section}"' in html_b, section
