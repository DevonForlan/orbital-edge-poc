#!/bin/bash
# Orbital Edge PoC demo - macOS launcher: QUICK PREVIEW (committed S01 timeline, no replay). Double-click this file in Finder.
# Uses only the Python runtime bundled in this folder (runtime-arm64 or runtime-x86_64, chosen automatically).
# Nothing is installed, no internet access is used, no administrator rights are needed.
HERE="$(cd "$(dirname "$0")" && pwd)"
QUICK_FLAG="--quick"

pause_end() {
    if [ -z "${OE_NO_PAUSE:-}" ]; then
        echo
        printf "Press any key to close this window..."
        read -r -n 1 -s
        echo
    fi
}

if [ "$(uname -s)" != "Darwin" ]; then
    echo "This launcher is for macOS. On Windows use the Windows folder."
    pause_end
    exit 1
fi

# Apple Silicon or Intel: the hardware decides (a Terminal running under Rosetta still reports x86_64 for uname).
ARCH="x86_64"
if [ "$(/usr/sbin/sysctl -n hw.optional.arm64 2>/dev/null)" = "1" ]; then
    ARCH="arm64"
fi
PY="$HERE/runtime-$ARCH/bin/python3.13"

if [ ! -x "$PY" ] || [ ! -f "$HERE/app/launcher/run_demo.py" ]; then
    echo "This folder is incomplete (missing runtime-$ARCH or app)."
    echo "Please extract the WHOLE zip file again (double-click the zip in Finder), then double-click this file again."
    echo "Do not run it from inside a zip preview."
    pause_end
    exit 1
fi

# A clean environment: only the bundled runtime is used (no Homebrew, no system or user Python packages).
export PATH="/usr/bin:/bin:/usr/sbin:/sbin"
unset PYTHONHOME PYTHONPATH PYTHONSTARTUP PYTHONUSERBASE PYTHONEXECUTABLE VIRTUAL_ENV CONDA_PREFIX PYTHONINSPECT
export OE_STRICT_RUNTIME=1

# Can the bundled interpreter start at all? (macOS blocks unsigned, quarantined programs until you allow them once.)
if ! "$PY" -I -B -c "import sys" >/dev/null 2>&1; then
    echo "macOS did not let the bundled Python start ($ARCH)."
    echo "This normally means that macOS has not been told yet that you trust this folder."
    echo "Safe steps (no global security setting needs to change):"
    echo "  1. Open System Settings > Privacy & Security, scroll down, and click 'Open Anyway' next to the message about"
    echo "     the blocked item (then confirm), and double-click this file again; OR"
    echo "  2. In Terminal, allow only this folder:  xattr -dr com.apple.quarantine \"$HERE\""
    echo "See README.txt (section 'macOS security prompts') for details."
    pause_end
    exit 1
fi

echo "Orbital Edge PoC demo - QUICK PREVIEW from the committed S01 timeline (no replay is run). Please wait..."
echo
"$PY" -I -B -X utf8 "$HERE/app/launcher/run_demo.py" $QUICK_FLAG "$@"
RC=$?
pause_end
exit $RC
