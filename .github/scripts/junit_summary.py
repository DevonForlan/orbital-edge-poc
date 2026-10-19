"""Render a JUnit XML file as a Markdown summary for $GITHUB_STEP_SUMMARY (stdlib only)."""

import sys
import xml.etree.ElementTree as ET
from pathlib import Path


def main() -> None:
    path, title = Path(sys.argv[1]), sys.argv[2]
    if not path.exists():
        print(f"### {title}\n\nNo JUnit report produced (tests did not run).")
        return
    root = ET.parse(path).getroot()
    suites = root.findall("testsuite") if root.tag == "testsuites" else [root]
    tot = {k: sum(int(s.get(k, 0)) for s in suites) for k in ("tests", "failures", "errors", "skipped")}
    secs = sum(float(s.get("time", 0)) for s in suites)
    passed = tot["tests"] - tot["failures"] - tot["errors"] - tot["skipped"]
    status = "PASSED" if tot["failures"] == tot["errors"] == 0 else "FAILED"
    print(f"### {title}: {status}\n")
    print("| tests | passed | failed | errors | skipped | time (s) |\n|---|---|---|---|---|---|")
    print(f"| {tot['tests']} | {passed} | {tot['failures']} | {tot['errors']} | {tot['skipped']} | {secs:.1f} |")
    bad = [tc for s in suites for tc in s.iter("testcase") if tc.find("failure") is not None or tc.find("error") is not None]
    if bad:
        print("\nFailing tests:\n")
        for tc in bad[:50]:
            print(f"- `{tc.get('classname')}::{tc.get('name')}`")


if __name__ == "__main__":
    main()
