"""Regenerate tests/golden/*.json (key-metric regression snapshots).

Run only after an INTENTIONAL behaviour change, and record the reason in DEVELOPMENT_STATUS.md:
    .venv\\Scripts\\python tools\\update_golden.py
"""

from __future__ import annotations

import json
from pathlib import Path

from orbital_edge.events.canonical import canonical_json, sha256_hex
from orbital_edge.experiments import runner
from orbital_edge.experiments.scenario import load_scenario

POC = Path(__file__).resolve().parents[1]
OUT = POC / "tests" / "golden"
POLICIES = ["fifo", "priority_only", "edf", "priority_edf", "orbital_edge", "oe_no_aging", "oe_no_sla_order",
            "oe_no_feasibility"]


def main() -> None:
    OUT.mkdir(exist_ok=True)
    for sid in ("S01_normal_workload", "S02_congestion"):
        s = load_scenario(POC / "scenarios" / f"{sid}.json")
        p = runner.prepare(s)
        pols = {}
        for name in POLICIES:
            res, m = runner.simulate(p, s, name)
            pols[name] = {"records_sha256": sha256_hex(canonical_json([r.to_dict() for r in res.records])),
                          "sla_met": m["overall"]["sla"]["met"],
                          "critical_p95_wait_s": m["critical"]["queue_wait_s"]["p95"]}
        data = {"scenario_id": sid, "input_fingerprint": p.fingerprint, "code_sha256": runner.code_fingerprint(),
                "policies": pols}
        (OUT / f"{sid}.json").write_text(json.dumps(data, indent=1, sort_keys=True) + "\n", encoding="utf-8")
        print(f"wrote {OUT / (sid + '.json')}")


if __name__ == "__main__":
    main()
