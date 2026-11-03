"""Evaluate the socket-event file written by net_audit.py: print '<total> <non-loopback>' and list offenders (test tooling)."""

import json
import re
import sys

LOOPBACK = re.compile(r"^\('?(127\.0\.0\.1|::1|localhost)'?,")
events = json.load(open(sys.argv[1], encoding="utf-8"))
bad = [e for e in events if not LOOPBACK.match(e["address"])]
print(len(events), len(bad))
for b in bad[:5]:
    print("!", b["event"], b["address"])
