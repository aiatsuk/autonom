#!/usr/bin/env bash
# Install the device tools Autonom drives — the ones the bundle cannot carry.
#
# Two classes, kept apart on purpose:
#   mechanical — a package manager can install it unattended (adb, mitmproxy, idb)
#   human      — needs a person: Xcode from the App Store, an Android AVD, a login
# plus optional tools, which unlock one extra capability and never fail the check:
#   scrcpy     — ships scrcpy-server for the Mobile Canvas scrcpy transport
#
# Read-only by default: it reports what is missing and the exact command to fix
# each, and exits non-zero if anything mechanical is missing. `--install` runs the
# mechanical class; `--install --with-scrcpy` also installs scrcpy; the human class
# is only ever printed. Idempotent — a tool already present is left alone.
set -euo pipefail

usage() { echo "usage: $0 [--install] [--with-scrcpy]"; }

DO_INSTALL=0
WITH_SCRCPY=0
for arg in "$@"; do
  case "$arg" in
    --install) DO_INSTALL=1 ;;
    --with-scrcpy) WITH_SCRCPY=1 ;;
    -h|--help) usage; exit 0 ;;
    *) usage >&2; exit 2 ;;
  esac
done

os="$(uname -s)"
missing_mechanical=0

have() { command -v "$1" >/dev/null 2>&1; }

# report <name> <present?> <install-command>
report() {
  local name="$1" present="$2" cmd="$3"
  if [ "$present" = "1" ]; then
    printf '  [ok]   %s\n' "$name"
    return
  fi
  printf '  [MISS] %s\n' "$name"
  printf '         %s\n' "$cmd"
}

run() {
  echo "  + $*"
  "$@"
}

echo "Autonom device tools ($os):"

# --- adb (Android) ---------------------------------------------------------
if have adb; then
  report adb 1 ""
else
  missing_mechanical=1
  if [ "$os" = "Darwin" ]; then
    cmd="brew install android-platform-tools"
  else
    cmd="sudo apt-get install -y android-tools-adb"
  fi
  report adb 0 "$cmd"
  if [ "$DO_INSTALL" = "1" ]; then
    if [ "$os" = "Darwin" ] && have brew; then run brew install android-platform-tools
    elif have apt-get; then run sudo apt-get install -y android-tools-adb
    else echo "         no supported package manager; install adb manually" >&2; fi
  fi
fi

# --- mitmproxy (network) ---------------------------------------------------
if have mitmdump; then
  report mitmproxy 1 ""
else
  missing_mechanical=1
  if [ "$os" = "Darwin" ] && have brew; then cmd="brew install mitmproxy"
  else cmd="pipx install mitmproxy   # or: python3 -m pip install --user mitmproxy"; fi
  report mitmproxy 0 "$cmd"
  if [ "$DO_INSTALL" = "1" ]; then
    if [ "$os" = "Darwin" ] && have brew; then run brew install mitmproxy
    elif have pipx; then run pipx install mitmproxy
    else echo "         install pipx first, then 'pipx install mitmproxy'" >&2; fi
  fi
fi

# --- idb (iOS UI; macOS only) ----------------------------------------------
if [ "$os" = "Darwin" ]; then
  if have idb; then
    report idb 1 ""
  else
    missing_mechanical=1
    # `brew trust` is not optional: Homebrew refuses to load a formula from a
    # third-party tap without it, and the resulting error names neither the tap
    # nor the fix. Leaving it out meant --install reliably tapped, then failed.
    # `--formula` keeps the grant to this one formula rather than the whole tap.
    # The client is pinned to Python 3.12: fb-idb does not work on Python 3.14
    # or newer, which is what pipx picks when left to itself (docs/INSTALL.md).
    idb_client_cmd="brew install python@3.12 pipx && pipx install --python \"\$(brew --prefix python@3.12)/bin/python3.12\" fb-idb"
    report idb 0 "brew tap facebook/fb && brew trust --formula facebook/fb/idb-companion && brew install idb-companion && $idb_client_cmd"
    if [ "$DO_INSTALL" = "1" ] && have brew; then
      run brew tap facebook/fb
      run brew trust --formula facebook/fb/idb-companion
      run brew install idb-companion
      python312="$(brew --prefix python@3.12)/bin/python3.12"
      [ -x "$python312" ] || run brew install python@3.12
      if ! have pipx || ! run pipx install --python "$python312" fb-idb; then
        echo "         then: $idb_client_cmd" >&2
      fi
    fi
  fi
fi

# --- optional: scrcpy (Mobile Canvas scrcpy transport) ---------------------
# Never sets missing_mechanical: without it `canvas serve --transport auto`
# falls back to screenrecord or screencap. The Canvas speaks scrcpy 4.1 only,
# and Autonom never downloads scrcpy-server itself — a package manager does.
SCRCPY_WANTED="4.1"

scrcpy_version() {
  local name="" version=""
  read -r name version _ < <(scrcpy --version 2>/dev/null) || true
  if [ "$name" = "scrcpy" ]; then printf '%s' "$version"; fi
}

echo
echo "Optional tools:"
if have scrcpy; then
  version="$(scrcpy_version)"
  if [ "$version" = "$SCRCPY_WANTED" ]; then
    report "scrcpy $version (Mobile Canvas scrcpy transport)" 1 ""
  else
    printf '  [OPT]  scrcpy %s found; the Mobile Canvas scrcpy transport needs %s\n' \
      "${version:-of unknown version}" "$SCRCPY_WANTED"
    printf '         or point AUTONOM_SCRCPY_SERVER at a scrcpy-server-v%s file\n' "$SCRCPY_WANTED"
  fi
else
  if [ "$os" = "Darwin" ]; then cmd="brew install scrcpy"
  else cmd="sudo apt-get install -y scrcpy   # distribution packages may predate $SCRCPY_WANTED"; fi
  printf '  [OPT]  scrcpy %s (Mobile Canvas scrcpy transport)\n' "$SCRCPY_WANTED"
  printf '         %s\n' "$cmd"
  if [ "$DO_INSTALL" = "1" ] && [ "$WITH_SCRCPY" = "1" ]; then
    if [ "$os" = "Darwin" ] && have brew; then run brew install scrcpy
    elif have apt-get; then run sudo apt-get install -y scrcpy
    else echo "         no supported package manager; install scrcpy $SCRCPY_WANTED manually" >&2; fi
  else
    echo "         optional: '--install --with-scrcpy' installs it"
  fi
fi

# --- human class (never auto) ----------------------------------------------
echo
echo "Human steps (not automated):"
if [ "$os" = "Darwin" ] && ! have xcrun; then
  echo "  - Xcode + iOS runtime: App Store -> Xcode, then 'xcodebuild -downloadPlatform iOS'"
fi
echo "  - Android emulator (AVD): Android Studio, or sdkmanager + avdmanager (google_apis image)"
echo "  - Trust the MITM CA on a device: 'autonom network attach --i-understand-mitm --install-ca'"
echo "    (per device, explicit consent — by design)"

echo
if [ "$missing_mechanical" = "1" ] && [ "$DO_INSTALL" = "0" ]; then
  echo "Mechanical tools missing. Re-run with --install to fetch them."
  exit 1
fi
echo "Bootstrap check complete."
