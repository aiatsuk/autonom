#!/bin/sh
# idb_companion for `idb --companion-path`, looking for simulators only.
#
# `idb connect <UDID>` first lists every target (`idb_companion --list 1`) to learn what
# the UDID is. With no iPhone attached that listing waits 5 s for one, and
# `idb connect` has no option to leave physical devices out. This adds
# `--only simulator` to a listing that names no filter and runs everything else as it
# came. `exec` keeps the pid, so idb registers the companion itself, and the process
# table shows it as if idb had started it directly. The companion is the one idb itself
# would take: its bundled one where that is installed, else the one on PATH.
companion=/opt/facebook/idb/bin/idb_companion
[ -x "$companion" ] || companion=$(command -v idb_companion) || {
  echo "idb_companion is not on PATH" >&2
  exit 127
}
list=no
only=no
for word in "$@"; do
  case "$word" in
    --list) list=yes ;;
    --only) only=yes ;;
  esac
done
if [ "$list" = yes ] && [ "$only" = no ]; then
  exec "$companion" "$@" --only simulator
fi
exec "$companion" "$@"
