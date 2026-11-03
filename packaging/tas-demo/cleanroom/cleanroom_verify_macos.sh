#!/bin/bash
# Clean-room check of the macOS part of the cross-platform TAS ZIP, the way an external recipient would use it.
#
#   cleanroom_verify_macos.sh <zip> [expected-arch: arm64 | x86_64]
#
# Copies ONLY the ZIP into a fresh folder outside any checkout (the folder name contains a space and non-ASCII
# characters on purpose), extracts it with `ditto -x -k` (the engine behind Finder's "Archive Utility") and again
# with `unzip`, and runs the launchers with a sanitised environment: PATH limited to the system folders, a private
# HOME, no PYTHON*/VIRTUAL_ENV variables, proxy variables pointing at a dead port. It then checks the fresh replay,
# the rerun, the quick preview, the dashboard, that nothing under app/ or runtime-*/ changed and no __pycache__ was
# created, that every socket endpoint of an audited replay is loopback, the incomplete-folder message and the
# fallback when the folder is not writable. It also RECORDS (without failing) the code-signature and Gatekeeper
# facts of the shipped binaries. Bash 3.2 compatible (the macOS default).
#
# This is a clean-room approximation on whatever Mac runs it: it is a fresh user-level folder and a sanitised
# environment, not a factory-new operating system, and a headless run cannot show Gatekeeper's dialog.
set -u
ZIP="${1:?usage: cleanroom_verify_macos.sh <zip> [arm64|x86_64]}"
EXPECT="${2:-}"
HERE="$(cd "$(dirname "$0")" && pwd)"
ZIP="$(cd "$(dirname "$ZIP")" && pwd)/$(basename "$ZIP")"
WORK="$(mktemp -d "${TMPDIR:-/tmp}/oe-cleanroom.XXXXXX")"
BOX="$WORK/TAS 測試 folder"
mkdir -p "$BOX" "$WORK/home" "$WORK/tmp"
FAILS=0
REPORT="$WORK/cleanroom_report.txt"

say()  { echo "$@" | tee -a "$REPORT"; }
pass() { say "  PASS  $1"; }
fail() { say "  FAIL  $1"; FAILS=$((FAILS + 1)); }
check() { if [ "$1" = "0" ]; then pass "$2"; else fail "$2"; fi; }      # check <exit-status> <what>
info() { say "  INFO  $1"; }

clean() {   # run a command in the sanitised environment
    env -i HOME="$WORK/home" TMPDIR="$WORK/tmp" PATH=/usr/bin:/bin:/usr/sbin:/sbin LANG=en_US.UTF-8 OE_NO_PAUSE=1 \
        http_proxy=http://127.0.0.1:9 https_proxy=http://127.0.0.1:9 all_proxy=http://127.0.0.1:9 NO_PROXY=127.0.0.1,localhost \
        "$@"
}
tree_hash() { ( cd "$1" && find . -type f -print0 | sort -z | xargs -0 shasum -a 256 | shasum -a 256 | cut -d' ' -f1 ); }

say "clean-room folder : $BOX"
say "machine           : $(uname -s) $(uname -m), macOS $(sw_vers -productVersion 2>/dev/null)"
HW_ARM="$(/usr/sbin/sysctl -n hw.optional.arm64 2>/dev/null)"
if [ "$HW_ARM" = "1" ]; then ARCH=arm64; else ARCH=x86_64; fi
say "hardware          : $ARCH"
[ -n "$EXPECT" ] && check "$([ "$ARCH" = "$EXPECT" ]; echo $?)" "this machine is $EXPECT hardware"

say "== isolation of the test environment"
cp "$ZIP" "$BOX/package.zip"
LEAK="$(clean sh -c 'command -v brew; command -v conda; command -v node' 2>/dev/null)"
check "$([ -z "$LEAK" ]; echo $?)" "brew, conda and node cannot be found on the test PATH"
info "system shims on the sanitised PATH (never used by the launcher): python3=$(clean sh -c 'command -v python3' 2>/dev/null) git=$(clean sh -c 'command -v git' 2>/dev/null) pip3=$(clean sh -c 'command -v pip3' 2>/dev/null)"

say "== extraction like a recipient (ditto = Archive Utility's engine)"
START=$SECONDS
ditto -x -k "$BOX/package.zip" "$BOX/extracted"
check "$?" "ditto -x -k extracts the ZIP"
EXTRACT_SECONDS=$((SECONDS - START))
ROOT="$BOX/extracted/Orbital_Edge_PoC_Demo"
MAC="$ROOT/macOS"
for f in README_FIRST.txt NOTICE.txt BUILD_INFO.json SHA256SUMS.txt docs/RUNBOOK.txt docs/EVIDENCE_SCOPE_AND_LIMITATIONS.txt \
         macOS/README.txt macOS/THIRD_PARTY_NOTICES.txt macOS/Start_Demo.command macOS/Start_Demo_Quick_Preview.command \
         macOS/runtime-arm64/bin/python3.13 macOS/runtime-x86_64/bin/python3.13; do
    check "$([ -f "$ROOT/$f" ]; echo $?)" "present: $f"
done
[ -d "$ROOT/Windows" ] && check "$([ -f "$ROOT/Windows/Start_Demo.bat" ]; echo $?)" "present: Windows/Start_Demo.bat (the combined ZIP)"
check "$([ -x "$MAC/Start_Demo.command" ] && [ -x "$MAC/Start_Demo_Quick_Preview.command" ]; echo $?)" "the .command launchers are executable after extraction"
check "$([ -x "$MAC/runtime-arm64/bin/python3.13" ] && [ -x "$MAC/runtime-x86_64/bin/python3.13" ]; echo $?)" "both bundled interpreters are executable after extraction"
check "$([ -z "$(find "$ROOT" -type l)" ]; echo $?)" "the package contains no symlinks"
mkdir -p "$BOX/unzip-copy" && unzip -q "$BOX/package.zip" -d "$BOX/unzip-copy"
check "$([ -x "$BOX/unzip-copy/Orbital_Edge_PoC_Demo/macOS/Start_Demo.command" ]; echo $?)" "unzip keeps the execute bit too"
rm -rf "$BOX/unzip-copy"

say "== architecture"
PY="$MAC/runtime-$ARCH/bin/python3.13"
FILEINFO="$(file "$PY")"
info "$FILEINFO"
case "$FILEINFO" in *"Mach-O 64-bit executable $ARCH"*) check 0 "runtime-$ARCH/bin/python3.13 is a $ARCH Mach-O executable";; *) check 1 "runtime-$ARCH/bin/python3.13 is a $ARCH Mach-O executable";; esac
OTHER=arm64; [ "$ARCH" = "arm64" ] && OTHER=x86_64
case "$(file "$MAC/runtime-$OTHER/bin/python3.13")" in *"$OTHER"*) check 0 "runtime-$OTHER is the other architecture (not used on this Mac)";; *) check 1 "runtime-$OTHER is the other architecture";; esac
BEFORE_APP="$(tree_hash "$MAC/app")"; BEFORE_RT="$(tree_hash "$MAC/runtime-$ARCH")"; BEFORE_RT2="$(tree_hash "$MAC/runtime-$OTHER")"

say "== fresh replay (Start_Demo.command, executed directly like Finder does)"
OPEN_ARGS="--no-open"; [ "${CLEANROOM_OPEN:-}" = "1" ] && OPEN_ARGS=""
START=$SECONDS
OUT1="$(clean "$MAC/Start_Demo.command" $OPEN_ARGS 2>"$WORK/err1.txt")"; RC1=$?
FRESH_SECONDS=$((SECONDS - START))
echo "$OUT1" | sed 's/^/    | /' | tee -a "$REPORT"
check "$RC1" "exit code 0"
has() { echo "$1" | grep -q -- "$2"; echo $?; }
check "$(has "$OUT1" 'DEMO OK (FRESH REPLAY)')" "prints DEMO OK (FRESH REPLAY)"
check "$(has "$OUT1" 'S01: 150 records -> 150 acknowledged; space downlinked (simulated): 150; audit chain valid: True')" "S01 result: 150 records, 150 acknowledged, 150 downlinked, audit valid"
check "$(has "$OUT1" 'dashboard OK: all 8 sections present; Event Queue lists 150 events')" "dashboard verified: 8 sections, 150 queue rows"
check "$(has "$OUT1" "platform       : darwin $ARCH")" "the launcher ran the $ARCH runtime on darwin"
check "$(has "$OUT1" 'bundled with this package')" "the bundled Python (not a system Python) was used"
if [ "${CLEANROOM_OPEN:-}" = "1" ]; then check "$(has "$OUT1" 'default browser open call succeeded')" "default browser open call succeeded"; fi
check "$([ ! -s "$WORK/err1.txt" ]; echo $?)" "nothing on stderr"
DASH="$(echo "$OUT1" | sed -n 's/^  dashboard : //p')"
LOGP="$(echo "$OUT1" | sed -n 's/^LOG=//p' | tail -1)"
case "$DASH" in */Orbital_Edge_PoC_Demo/macOS/output/run-*) check 0 "dashboard written under <package>/output (recipient-writable)";; *) check 1 "dashboard written under <package>/output ($DASH)";; esac
check "$([ -f "$LOGP" ]; echo $?)" "log written under <package>/output/logs"
PAGE="$(cat "$DASH")"
DASH_BYTES="$(wc -c < "$DASH" | tr -d ' ')"
for s in "Executive Overview" "End-to-End Flow" "Scenario Results" "Policy Comparison" "Trade-offs and Limitations" "Event Queue" "Event Detail / Lifecycle" "Technical Evidence"; do
    check "$(echo "$PAGE" | grep -q "<h2[^>]*>$s</h2>"; echo $?)" "dashboard section: $s"
done
check "$(echo "$PAGE" | grep -q -e '<script' -e 'https\?://'; [ $? -ne 0 ]; echo $?)" "dashboard has no script and no external URL"
check "$(echo "$PAGE" | grep -q -e '/Users/' -e "$HOME"; [ $? -ne 0 ]; echo $?)" "dashboard contains no user path"
RUNDIR="$(dirname "$DASH")"
FPR="$(grep -o '"run_fingerprint": "[0-9a-f]*"' "$RUNDIR/e2e/S01/manifest.json")"
FPC="$(grep -o '"run_fingerprint": "[0-9a-f]*"' "$MAC/app/reports/e2e/S01/manifest.json")"
check "$([ -n "$FPR" ] && [ "$FPR" = "$FPC" ]; echo $?)" "the fresh run reproduces the committed S01 run fingerprint (deterministic simulator)"
check "$(grep -q -e '/Users/' -e "$HOME" "$RUNDIR/e2e/S01/manifest.json"; [ $? -ne 0 ]; echo $?)" "fresh manifest contains no user path"
check "$(grep -q 'DEMO OK' "$LOGP"; echo $?)" "log records DEMO OK"

say "== rerun"
START=$SECONDS
sleep 1
OUT2="$(clean "$MAC/Start_Demo.command" --no-open 2>&1)"; RC2=$?
RERUN_SECONDS=$((SECONDS - START - 1))
check "$([ "$RC2" = 0 ] && echo "$OUT2" | grep -q 'DEMO OK (FRESH REPLAY)'; echo $?)" "rerun exits 0 with DEMO OK (took $RERUN_SECONDS s)"
DASH2="$(echo "$OUT2" | sed -n 's/^  dashboard : //p')"
check "$([ -n "$DASH2" ] && [ "$DASH2" != "$DASH" ] && [ -f "$DASH" ] && [ -f "$DASH2" ]; echo $?)" "rerun creates a new run folder; the first run is kept"

say "== quick preview (Start_Demo_Quick_Preview.command)"
START=$SECONDS
OUT3="$(clean "$MAC/Start_Demo_Quick_Preview.command" --no-open 2>&1)"; RC3=$?
QUICK_SECONDS=$((SECONDS - START))
check "$([ "$RC3" = 0 ] && echo "$OUT3" | grep -q 'DEMO OK (QUICK PREVIEW)' && echo "$OUT3" | grep -q 'No replay was executed'; echo $?)" "quick preview is clearly labelled and exits 0 (took $QUICK_SECONDS s)"
check "$(echo "$OUT3" | grep -q 'QUICK_PREVIEW.html'; echo $?)" "quick preview file name carries QUICK_PREVIEW"

say "== nothing in app/ or runtime-*/ changed; no caches"
check "$([ "$(tree_hash "$MAC/app")" = "$BEFORE_APP" ]; echo $?)" "app/ is byte-identical after three runs"
check "$([ "$(tree_hash "$MAC/runtime-$ARCH")" = "$BEFORE_RT" ] && [ "$(tree_hash "$MAC/runtime-$OTHER")" = "$BEFORE_RT2" ]; echo $?)" "both runtime folders are byte-identical after three runs (nothing was installed)"
check "$([ -z "$(find "$ROOT" -name __pycache__)" ]; echo $?)" "no __pycache__ folder was created in the package"
check "$([ -d "$MAC/output/_pycache" ]; echo $?)" "bytecode went to output/_pycache instead"

say "== network audit of the replay (every socket endpoint must be loopback)"
mkdir -p "$WORK/audit" && cp "$HERE/net_audit.py" "$WORK/audit/"
( cd "$MAC/app/poc" && clean env PYTHONPATH="$MAC/app/poc/src" PYTHONNOUSERSITE=1 PYTHONPYCACHEPREFIX="$WORK/tmp/pyc" \
    "$PY" -B -s -X utf8 "$WORK/audit/net_audit.py" "$WORK/audit/events.json" -m orbital_edge.cli e2e-replay S01 --out "$WORK/audit/out" >/dev/null 2>"$WORK/audit/err.txt" )
check "$([ -f "$WORK/audit/events.json" ]; echo $?)" "audited replay completed"
cp "$HERE/audit_check.py" "$WORK/audit/"
AUDIT="$(clean "$PY" -I -B "$WORK/audit/audit_check.py" "$WORK/audit/events.json")"
echo "$AUDIT" | sed 's/^/    socket events (total, non-loopback): /' | head -1 | tee -a "$REPORT"
TOTAL="$(echo "$AUDIT" | head -1 | cut -d' ' -f1)"; BAD="$(echo "$AUDIT" | head -1 | cut -d' ' -f2)"
check "$([ "${TOTAL:-0}" -gt 0 ] && [ "${BAD:-1}" = "0" ]; echo $?)" "all recorded socket endpoints are loopback (and some were recorded, so the audit hook worked)"
check "$([ -z "$(find "$ROOT" -name __pycache__)" ]; echo $?)" "still no __pycache__ in the package after the audited run"

say "== failure message of an incomplete folder (the launcher alone)"
mkdir -p "$BOX/lone" && cp "$MAC/Start_Demo.command" "$BOX/lone/"
OUTL="$(clean "$BOX/lone/Start_Demo.command" 2>&1)"; RCL=$?
check "$([ "$RCL" = 1 ] && echo "$OUTL" | grep -q 'incomplete' && echo "$OUTL" | grep -q 'WHOLE zip'; echo $?)" "a lone Start_Demo.command says to extract the whole ZIP and exits 1"

say "== package folder not writable -> per-user fallback"
mkdir -p "$BOX/ro" && ditto -x -k "$BOX/package.zip" "$BOX/ro"
ROMAC="$BOX/ro/Orbital_Edge_PoC_Demo/macOS"
chmod a-w "$ROMAC"
OUTR="$(clean "$ROMAC/Start_Demo_Quick_Preview.command" --no-open 2>&1)"; RCR=$?
chmod u+w "$ROMAC"
check "$([ "$RCR" = 0 ] && echo "$OUTR" | grep -q 'DEMO OK' && echo "$OUTR" | grep -q "/home/Library/Application Support/Orbital_Edge_PoC_Demo/output"; echo $?)" "read-only package folder falls back to ~/Library/Application Support/Orbital_Edge_PoC_Demo/output"

say "== recorded facts (not pass/fail): signing and Gatekeeper"
for a in arm64 x86_64; do
    P="$MAC/runtime-$a/bin/python3.13"
    info "codesign -dv runtime-$a/bin/python3.13: $(codesign -dv --verbose=2 "$P" 2>&1 | tr '\n' ' ' | cut -c1-300)"
    info "codesign --verify runtime-$a (exit $(codesign --verify --verbose "$P" >/dev/null 2>&1; echo $?))"
done
info "spctl --assess --type execute runtime-$ARCH/bin/python3.13: $(spctl --assess --type execute -vv "$PY" 2>&1 | tr '\n' ' ' | cut -c1-200)"
info "quarantine attribute on the extracted launcher: '$(xattr -p com.apple.quarantine "$MAC/Start_Demo.command" 2>&1 | cut -c1-60)'"
xattr -w com.apple.quarantine "0083;5f5e1000;Safari;" "$MAC/Start_Demo.command" "$PY" 2>/dev/null
QOUT="$(clean "$PY" -I -B -c 'print("python started with a quarantine attribute")' 2>&1)"
info "interpreter carrying a quarantine attribute, started from a script (no GUI): exit $? -> $(echo "$QOUT" | tr '\n' ' ' | cut -c1-200)"
xattr -d com.apple.quarantine "$MAC/Start_Demo.command" "$PY" 2>/dev/null

say ""
say "zip $(( $(stat -f %z "$ZIP") / 1048576 )) MB, extracted $(du -sk "$ROOT" | cut -f1 | awk '{printf "%.0f", $1/1024}') MB (whole package), macOS folder $(du -sk "$MAC" | cut -f1 | awk '{printf "%.0f", $1/1024}') MB, one runtime $(du -sk "$MAC/runtime-$ARCH" | cut -f1 | awk '{printf "%.0f", $1/1024}') MB, extract ${EXTRACT_SECONDS} s, fresh ${FRESH_SECONDS} s, rerun ${RERUN_SECONDS} s, quick ${QUICK_SECONDS} s, dashboard ${DASH_BYTES} bytes"
say "machine ${ARCH}; work folder $WORK"
if [ "$FAILS" = "0" ]; then say "CLEANROOM PASS ($ARCH)"; exit 0; else say "CLEANROOM FAIL ($FAILS) ($ARCH)"; exit 1; fi
