"""Network audit wrapper for the clean-room check (test tooling; NOT shipped in the package).

    runtime\\python.exe -I net_audit.py <audit-json> -m <module> [args...]

Runs a module exactly like ``python -m`` would, with a ``sys.addaudithook`` that records every socket event
(connect, bind, sendto, name resolution) made by any thread of the process. Afterwards the clean-room script
asserts that every endpoint is loopback; a single non-loopback event fails the check.
"""

import atexit
import json
import runpy
import sys

out = sys.argv[1]
module = sys.argv[3]
events = []


def _hook(event, args):
    if event in ("socket.connect", "socket.bind", "socket.sendto"):
        events.append({"event": event, "address": repr(args[1])})
    elif event in ("socket.getaddrinfo", "socket.gethostbyname", "socket.gethostbyaddr"):
        events.append({"event": event, "address": repr(args[:2]) if event == "socket.getaddrinfo" else repr(args)})


def _dump():
    with open(out, "w", encoding="utf-8") as f:
        json.dump(events, f)


sys.addaudithook(_hook)
atexit.register(_dump)
sys.argv = [module] + sys.argv[4:]
runpy.run_module(module, run_name="__main__", alter_sys=True)
