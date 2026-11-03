"""Orbital Edge PoC - portable demo launcher (runs on the bundled Python; nothing is installed).

    runtime\\python.exe -I app\\launcher\\run_demo.py [--quick] [--no-open]

Fresh replay (default): replays scenario S01 end to end (simulated space hop -> loopback webhooks ->
acknowledgments), builds the dashboard from that fresh timeline, checks the page and opens it.
Quick preview (--quick): opens a dashboard built from the committed, pre-generated S01 timeline; no replay is
executed. The two are labelled differently on screen, in the log and in the file name.

Local, controlled proof of concept: the space hop is a simulation, delivery runs over loopback only. No network
access is needed or used. Outputs go to the ``output`` folder next to the launcher (or a per-user folder when that
is not writable), never into the program files.
"""

from __future__ import annotations

import argparse
import json
import os
import platform
import re
import subprocess
import sys
import tempfile
import time
import webbrowser
from datetime import datetime
from pathlib import Path

APP = Path(__file__).resolve().parent.parent          # <package>/app
PKG = APP.parent                                      # <package>
POC = APP / "poc"
SRC = POC / "src"

SECTIONS = ("Executive Overview", "End-to-End Flow", "Scenario Results", "Policy Comparison",
            "Trade-offs and Limitations", "Event Queue", "Event Detail / Lifecycle", "Technical Evidence")
PYCACHE: Path | None = None           # bytecode cache outside the program files (set in main)
STRICT = os.environ.get("OE_STRICT_RUNTIME") == "1"      # set by the packaged launchers: libraries must come from the bundled runtime
SCOPE = "controlled local PoC - simulated space hop, loopback ground hop; not a flight, mission or TAS result"


class DemoError(Exception):
    pass


class Logger:
    def __init__(self, path: Path | None):
        self.path = path

    def say(self, text: str = "") -> None:
        try:
            print(text, flush=True)
        except UnicodeEncodeError:
            print(text.encode("ascii", "replace").decode("ascii"), flush=True)
        self.write(text)

    def write(self, text: str) -> None:
        if self.path is not None:
            with open(self.path, "a", encoding="utf-8") as f:
                f.write(f"[{datetime.now():%H:%M:%S}] {text}\n")


def _writable(p: Path) -> bool:
    try:
        p.mkdir(parents=True, exist_ok=True)
        probe = p / ".write-test"
        probe.write_text("ok", encoding="ascii")
        probe.unlink()
        return True
    except OSError:
        return False


def choose_output_root() -> Path:
    override = os.environ.get("OE_DEMO_OUTPUT")
    if override:
        return Path(override)
    first = PKG / "output"
    if _writable(first):
        return first
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / "Orbital_Edge_PoC_Demo" / "output"
    base = os.environ.get("LOCALAPPDATA") or tempfile.gettempdir()
    return Path(base) / "Orbital_Edge_PoC_Demo" / "output"


def child_env() -> dict[str, str]:
    env = dict(os.environ)
    env["PYTHONUTF8"] = "1"
    env["PYTHONIOENCODING"] = "utf-8"
    env["PYTHONNOUSERSITE"] = "1"
    env["PYTHONPATH"] = str(SRC)          # ignored by the Windows bundled interpreter (its ._pth already lists it)
    env.pop("PYTHONHOME", None)
    env.pop("PYTHONSTARTUP", None)
    env.pop("PYTHONDONTWRITEBYTECODE", None)
    if PYCACHE is not None:               # compiled bytecode goes next to the outputs, never into the program files
        env["PYTHONPYCACHEPREFIX"] = str(PYCACHE)
    return env


def run_child(log: Logger, args: list[str], *, cwd: Path = POC) -> subprocess.CompletedProcess:
    cmd = [sys.executable, *args]
    log.write("$ " + " ".join(cmd) + f"  (cwd {cwd})")
    r = subprocess.run(cmd, cwd=cwd, env=child_env(), capture_output=True, text=True, encoding="utf-8",
                       errors="replace")
    log.write(f"exit code {r.returncode}")
    if r.stdout.strip():
        log.write("--- stdout ---\n" + r.stdout.rstrip())
    if r.stderr.strip():
        log.write("--- stderr ---\n" + r.stderr.rstrip())
    if r.returncode != 0:
        tail = " | ".join((r.stderr + "\n" + r.stdout).strip().splitlines()[-4:])
        raise DemoError(f"command failed (exit {r.returncode}): {tail}")
    return r


def verify_page(html: str, timeline: dict) -> int:
    events = timeline["events"]
    n = len(events)
    if n < 1:
        raise DemoError("the timeline contains no events")
    missing = [s for s in SECTIONS if f">{s}<" not in html]
    if missing:
        raise DemoError("the dashboard lacks sections: " + ", ".join(missing))
    for needle in (events[0]["event_id"], events[-1]["event_id"]):
        if needle not in html:
            raise DemoError(f"the dashboard does not contain: {needle}")
    rows = len(re.findall(r'data-src="queue:[^"]*:event_id"', html))
    if rows != n:
        raise DemoError(f"Event Queue rows ({rows}) differ from timeline events ({n})")
    return n


def open_page(log: Logger, path: Path) -> str:
    try:
        if hasattr(os, "startfile"):
            os.startfile(str(path))      # type: ignore[attr-defined]  # Windows: default browser
        elif sys.platform == "darwin":
            r = subprocess.run(["/usr/bin/open", str(path)], capture_output=True, text=True)
            if r.returncode != 0:
                raise OSError(r.stderr.strip() or f"open exited with {r.returncode}")
        elif not webbrowser.open(path.as_uri()):
            raise OSError("no browser was found")
        return "default browser open call succeeded"
    except OSError as exc:
        log.say(f"WARNING: could not open the browser automatically ({exc}).")
        log.say(f"Open this file manually: {path}")
        return "open call failed; open the file manually"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--quick", action="store_true", help="quick preview from the committed S01 timeline (no replay)")
    ap.add_argument("--no-open", action="store_true", help="build and verify, but do not open the browser")
    a = ap.parse_args(argv)
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(errors="replace")
        except (AttributeError, ValueError):
            pass

    global PYCACHE
    out_root = choose_output_root()
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    mode = "QUICK PREVIEW" if a.quick else "FRESH REPLAY"
    run_dir = out_root / f"run-{stamp}{'-preview' if a.quick else ''}"
    logs = out_root / "logs"
    log = Logger(None)
    stage = "startup"
    t0 = time.monotonic()
    try:
        logs.mkdir(parents=True, exist_ok=True)
        log = Logger(logs / f"demo-{stamp}.log")
        log_path = log.path
        log.say(f"Orbital Edge PoC - demo ({mode})")
        log.say("Local controlled proof of concept. No internet access and no installation are used.")
        log.say(f"package folder : {PKG}")
        log.say(f"output folder  : {out_root}")
        log.say(f"platform       : {sys.platform} {platform.machine()}")
        log.say(f"LOG={log_path}")

        stage = "check the package"
        for need in (SRC / "orbital_edge" / "cli.py", POC / "scenarios" / "S01_normal_workload.json",
                     APP / "reports" / "runs", APP / "reports" / "phase5" / "paired_comparisons.json"):
            if not need.exists():
                raise DemoError(f"the package is incomplete (missing {need.relative_to(PKG)}); extract the whole ZIP again")
        PYCACHE = out_root / "_pycache"
        probe = run_child(log, ["-c", "import orbital_edge, pydantic; print(orbital_edge.__file__); print(pydantic.__file__)"])
        where, lib = probe.stdout.strip().splitlines()[:2]
        if Path(where).resolve().parent.parent.parent.parent != APP.resolve():
            raise DemoError("the program is not loading the packaged code: " + where)
        if STRICT and PKG.resolve() not in Path(lib).resolve().parents:
            raise DemoError("the program is not loading the packaged libraries: " + lib)
        log.say(f"Python {sys.version.split()[0]} (bundled with this package), packaged code loaded")

        run_dir.mkdir(parents=True, exist_ok=True)
        if a.quick:
            stage = "use the committed S01 timeline (quick preview, no replay)"
            log.say(f"==> {stage}")
            timeline_path = APP / "reports" / "e2e" / "S01" / "timeline.json"
            summary = None
            html_path = run_dir / "Orbital_Edge_Dashboard_QUICK_PREVIEW.html"
        else:
            stage = "replay S01 end to end (simulated space hop -> loopback webhooks -> acknowledgments)"
            log.say(f"==> {stage}")
            e2e = run_dir / "e2e"
            r = run_child(log, ["-m", "orbital_edge.cli", "e2e-replay", "S01", "--out", str(e2e)])
            timeline_path = e2e / "S01" / "timeline.json"
            if not timeline_path.is_file():
                raise DemoError("the replay did not produce a timeline")
            summary = json.loads(r.stdout)
            if not summary.get("audit_valid"):
                raise DemoError("the replay reports an invalid audit chain")
            counts = summary["counts"]
            outcomes = ", ".join(f"{v} {k}" for k, v in counts["events_by_outcome"].items())
            log.say(f"S01: {counts['records']} records -> {outcomes}; space downlinked (simulated): "
                    f"{counts['space']['downlinked']}; audit chain valid: {summary['audit_valid']}")
            html_path = run_dir / "Orbital_Edge_Dashboard.html"

        stage = "build the dashboard from the timeline"
        log.say(f"==> {stage}")
        run_child(log, ["-m", "orbital_edge.dashboard", "--runs", str(APP / "reports" / "runs"),
                        "--phase5", str(APP / "reports" / "phase5"), "--timeline", str(timeline_path),
                        "--out", str(html_path)])
        if not html_path.is_file():
            raise DemoError("the dashboard was not written")

        stage = "verify the dashboard"
        log.say(f"==> {stage}")
        html = html_path.read_text(encoding="utf-8")
        timeline = json.loads(timeline_path.read_text(encoding="utf-8"))
        n = verify_page(html, timeline)
        log.say(f"dashboard OK: all 8 sections present; Event Queue lists {n} events")

        opened = "browser not opened (--no-open)"
        if not a.no_open:
            stage = "open the dashboard in the default browser"
            log.say(f"==> {stage}")
            opened = open_page(log, html_path)

        log.say("")
        log.say(f"DEMO OK ({mode})")
        if a.quick:
            log.say("  QUICK PREVIEW: this page was built from the committed, pre-generated S01 timeline.")
            log.say("  No replay was executed in this run. Use Start_Demo.bat for a fresh replay.")
        else:
            log.say("  FRESH REPLAY: S01 was executed just now from the packaged program.")
        log.say(f"  dashboard : {html_path}")
        log.say(f"  timeline  : {timeline_path}")
        log.say(f"  browser   : {opened}")
        log.say(f"  duration  : {time.monotonic() - t0:.1f} s")
        log.say(f"  scope     : {SCOPE}")
        log.say(f"LOG={log_path}")
        return 0
    except Exception as exc:                       # noqa: BLE001 - the launcher must always explain a failure
        msg = str(exc) if isinstance(exc, DemoError) else f"{type(exc).__name__}: {exc}"
        log.write(f"FAILED at stage '{stage}': {msg}")
        print("", flush=True)
        print("DEMO FAILED", flush=True)
        print(f"  stage : {stage}", flush=True)
        print(f"  error : {msg}", flush=True)
        if log.path is not None:
            print(f"LOG={log.path}", flush=True)
            print("  Please send this log file if you ask for help.", flush=True)
        else:
            print("  (no log: the failure happened before the log could be created)", flush=True)
        return 1


if __name__ == "__main__":
    sys.exit(main())
