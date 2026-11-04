# TAS Review Pack: generation note

`Orbital_Edge_TAS_Review_Pack.pdf` is a single 11-page A4 landscape document: a short proposal (pages 2 to 4), a technical
validation brief (pages 5 to 10) and demo access (page 11). It was built for Issue #63. The portable demo ZIPs
(Issue #51) stay separate delivery artefacts.

## Source files (editable)

| File | Role |
|---|---|
| `build_review_pack.py` | Page content and layout (HTML) and the PDF render. Every number is read from committed evidence at build time: `reports/runs/<scenario>/<run>/metrics.json`, `reports/e2e/S01|S10/manifest.json`. No result is typed by hand. |
| `review_pack.css` | Visual style (navy and cyan, as in the dashboard; light pages for reading and printing). |
| `verify_review_pack.py` | Quality gates on the finished PDF. |

## Build

```bash
python docs/tas-review-pack/build_review_pack.py          # writes dist/tas-review-pack/
python docs/tas-review-pack/build_review_pack.py --no-pdf # HTML only
```

Needs Python 3.11+ (standard library only) and a locally installed Chrome or Edge, which renders the HTML to PDF
(`--print-to-pdf`, A4 landscape, no margins, no header or footer). Output: `Orbital_Edge_TAS_Review_Pack.html`,
`Orbital_Edge_TAS_Review_Pack.pdf` and its `.sha256` in `dist/tas-review-pack/` (git-ignored; the repository does not
store `*.pdf` files). The PDF is not byte-reproducible (the browser embeds a creation timestamp); the content is.

## Verify

```bash
pip install pymupdf pyspellchecker        # in any scratch environment
python docs/tas-review-pack/verify_review_pack.py dist/tas-review-pack/Orbital_Edge_TAS_Review_Pack.pdf
```

Checks: page count 8 to 12 and A4 landscape; 36 quoted numbers compared with `reports/RESULTS_SUMMARY.md` and the e2e manifests (a
source independent of the generator); forbidden claim wording (flight or TAS validation, production or operational readiness, real
satellite latency, end-to-end latency, and so on) appears only inside a negation; no text outside the margins and none over the footer;
no local paths or secrets; spelling. Pages were also inspected as images.

## Evidence rules followed

Space side = controlled simulation; ground side = local loopback measurement; S10 = public NASA FIRMS replay input; no TAS mission data,
no flight validation, no production-readiness claim, and no end-to-end latency (simulated and wall-clock time are never added).
Adverse results (level-2 cost in S02, critical wait cost in S06, adverse sweep cells, no scheduler v0.2 adopted) are shown.
Claim wording follows `validation/CLAIMS_REGISTER.md`. AI-assisted; the project owner must review the PDF before external use.
