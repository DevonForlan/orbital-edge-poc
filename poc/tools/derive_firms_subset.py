"""Derive a regional subset of a raw FIRMS CSV without modifying the raw file.

    python -I tools/derive_firms_subset.py RAW.csv OUT.csv --bbox MINLON MINLAT MAXLON MAXLAT

Rows are kept verbatim and in original order. A provenance sidecar is written
next to OUT.csv that records the raw file's hash and the derivation parameters.
"""

import argparse
import csv
import hashlib
import json
from pathlib import Path


def sha256(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("raw")
    ap.add_argument("out")
    ap.add_argument("--bbox", nargs=4, type=float, required=True)
    ap.add_argument("--label", required=True)
    a = ap.parse_args()
    raw, out = Path(a.raw), Path(a.out)
    meta = json.loads(raw.with_name(raw.name + ".provenance.json").read_text(encoding="utf-8"))
    if sha256(raw) != meta["sha256"]:
        raise SystemExit("raw file hash does not match its provenance sidecar")
    x0, y0, x1, y1 = a.bbox
    with open(raw, newline="", encoding="utf-8") as fi, open(out, "w", newline="", encoding="utf-8") as fo:
        r = csv.reader(fi)
        w = csv.writer(fo, lineterminator="\n")
        header = next(r)
        w.writerow(header)
        lon_i, lat_i = header.index("longitude"), header.index("latitude")
        n = 0
        for row in r:
            if x0 <= float(row[lon_i]) <= x1 and y0 <= float(row[lat_i]) <= y1:
                w.writerow(row)
                n += 1
    side = {k: meta[k] for k in ("dataset", "instrument", "provider", "product", "retrieval_uri", "retrieved_at",
                                  "license_note")}
    side.update({
        "sha256": sha256(out),
        "rows": n,
        "derived_from": {"file": raw.name, "sha256": meta["sha256"]},
        "derivation": {"tool": "tools/derive_firms_subset.py", "bbox": a.bbox, "label": a.label,
                       "rule": "keep rows with bbox[0]<=longitude<=bbox[2] and bbox[1]<=latitude<=bbox[3]; "
                               "rows verbatim, original order"},
        "caveats": meta.get("caveats", []),
    })
    out.with_name(out.name + ".provenance.json").write_text(json.dumps(side, indent=2) + "\n", encoding="utf-8")
    print(f"wrote {out} ({n} rows)")


if __name__ == "__main__":
    main()
