"""Build the reproducibility manifest of the Orbital Edge PoC (Issue #6).

Stdlib only, offline. Every path in the output is repository-relative (POSIX
separators); no absolute path, home directory or user name is written.
Schema: ``validation/reproducibility_manifest.schema.json``.

Usage (from the repository root)::

    python tools/build_repro_manifest.py                      # JSON to stdout
    python tools/build_repro_manifest.py --out repro_manifest.json
    python tools/build_repro_manifest.py --artifact path/to/export.json   # extra repo-relative artefact

The manifest records *what* was present; it does not run anything and makes no
claim about results. Evidence classes are documented in ``validation/README.md``.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import platform
import subprocess
import sys
from datetime import datetime, timezone
from importlib import metadata
from pathlib import Path

MANIFEST_VERSION = "repro-manifest/1.0"
REPO_ROOT = Path(__file__).resolve().parent.parent

# group -> glob patterns, relative to the repository root
GROUPS: dict[str, tuple[str, ...]] = {
    "schemas": ("poc/schemas/*.json",),
    "scenarios": ("poc/scenarios/*.json",),
    "mission_profiles": ("poc/scenarios/mission_profiles/*.json",),
    "policies": ("poc/policies/*.json",),
    "sweep_configs": ("poc/sweeps/*.json",),
    "delivery_configs": ("poc/delivery/*.json",),
    "datasets": ("poc/datasets/public/*/*.csv", "poc/datasets/public/*/*.provenance.json"),
    "golden": ("poc/tests/golden/*.json",),
    "artifacts": (
        "reports/phase5/*.json",
        "reports/phase5/*.csv",
        "reports/phase6/*.json",
        "reports/runs/*/*/manifest.json",
        "reports/runs/*/*/metrics.json",
        "reports/runs/*/*/comparison.md",
    ),
}

DISCLAIMER = (
    "File inventory for reproducibility only. Simulation parameters are CONTROLLED_ASSUMPTIONs; "
    "simulation outputs are MEASURED_SIMULATION_RESULTs; delivery timings are LOCAL_MEASUREMENTs "
    "over loopback; NASA FIRMS files are PUBLIC_DATA_REPLAY input. Nothing here is a mission, "
    "flight or TAS measurement."
)


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def rel(path: Path, root: Path) -> str:
    """Repository-relative POSIX path; refuses anything outside the repository."""
    return path.resolve().relative_to(root.resolve()).as_posix()


def file_entry(path: Path, root: Path) -> dict:
    return {"path": rel(path, root), "sha256": sha256_file(path), "bytes": path.stat().st_size}


def collect(root: Path, patterns: tuple[str, ...]) -> list[dict]:
    paths = {p for pat in patterns for p in root.glob(pat) if p.is_file()}
    return sorted((file_entry(p, root) for p in paths), key=lambda e: e["path"])


def git_state(root: Path) -> dict:
    def run(*args: str) -> str | None:
        try:
            out = subprocess.run(["git", "-C", str(root), *args], capture_output=True,
                                 text=True, timeout=30, check=True)
        except (OSError, subprocess.SubprocessError):
            return None
        return out.stdout.strip()

    sha = run("rev-parse", "HEAD")
    status = run("status", "--porcelain", "--untracked-files=no")
    return {"sha": sha if sha else None, "dirty": None if status is None else bool(status)}


def locked_dependencies(lock: Path) -> list[dict]:
    deps = []
    for line in lock.read_text(encoding="utf-8").splitlines():
        line = line.split("#", 1)[0].strip()
        if not line or "==" not in line:
            continue
        name, version = (s.strip() for s in line.split("==", 1))
        try:
            installed = metadata.version(name)
        except metadata.PackageNotFoundError:
            installed = None
        deps.append({"name": name, "locked": version, "installed": installed})
    return sorted(deps, key=lambda d: d["name"].lower())


def build(root: Path = REPO_ROOT, *, generated_at: str | None = None,
          extra_artifacts: list[str] | None = None) -> dict:
    root = root.resolve()
    lock = root / "poc" / "requirements-lock.txt"
    files = {group: collect(root, pats) for group, pats in GROUPS.items()}
    for item in extra_artifacts or []:
        p = Path(item)
        if p.is_absolute():
            raise ValueError("--artifact must be repository-relative")
        p = (root / p).resolve()
        rel(p, root)  # ValueError if outside the repository
        if not p.is_file():
            raise FileNotFoundError(item)
        entry = file_entry(p, root)
        if entry["path"] not in {e["path"] for e in files["artifacts"]}:
            files["artifacts"].append(entry)
    files["artifacts"].sort(key=lambda e: e["path"])
    return {
        "manifest_version": MANIFEST_VERSION,
        "generated_at": generated_at or datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "disclaimer": DISCLAIMER,
        "repository": git_state(root),
        "python": {
            "version": platform.python_version(),
            "implementation": platform.python_implementation(),
        },
        "platform": {"system": platform.system(), "machine": platform.machine()},
        "lockfile": file_entry(lock, root),
        "dependencies": locked_dependencies(lock),
        "files": files,
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--out", help="write JSON here instead of stdout")
    ap.add_argument("--artifact", action="append", default=[],
                    help="extra repository-relative artefact to hash (repeatable)")
    ap.add_argument("--generated-at", help="fixed ISO UTC timestamp (for byte-identical output)")
    args = ap.parse_args(argv)
    doc = build(generated_at=args.generated_at, extra_artifacts=args.artifact)
    text = json.dumps(doc, indent=2, sort_keys=True) + "\n"
    if args.out:
        Path(args.out).write_text(text, encoding="utf-8", newline="\n")
    else:
        sys.stdout.write(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
