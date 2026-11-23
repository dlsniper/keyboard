#!/usr/bin/env bash
# Every check in one command; one summary line per step, exit 1 if any step fails. Changes no tracked file.
#   tools/all.sh          file formats, ERC / DRC / self-checks (kicad-check.sh), DRC + parity per routed board
#                         (pcb_check.sh: 0 errors, 0 parity, 0 unconnected), ESD stubs (esd_stub.py)
#                         screw seats (screw_clear.py), antenna distance (antenna_clear.py)
#   tools/all.sh --fab    the same, then the fab outputs of every board (tools/fab.py -> build/fab/)
# Full logs: build/all/<step>.log
set -uo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
PY=/Applications/KiCad/KiCad.app/Contents/Frameworks/Python.framework/Versions/Current/bin/python3
LOG="$ROOT/build/all"; mkdir -p "$LOG"
fail=0
step() {             # name, command...
  local name="$1"; shift
  if "$@" > "$LOG/$name.log" 2>&1; then echo "ok    $name"; else echo "FAIL  $name   (build/all/$name.log)"; fail=1; fi
}
step formats "$ROOT/tools/kicad_format.sh" --check
step kicad-check "$ROOT/tools/kicad-check.sh"
boards=()
for d in "$ROOT"/hardware/*/; do
  n="$(basename "$d")"
  [ -f "$d/$n.kicad_pcb" ] && grep -q '(footprint ' "$d/$n.kicad_pcb" && boards+=("$n")      # placed boards, plates included
done
for n in "${boards[@]}"; do
  out="$("$ROOT/tools/pcb_check.sh" "$n" 2>&1)"
  echo "$out" > "$LOG/pcb-$n.log"
  if echo "$out" | head -1 | grep -q ": 0 errors, 0 parity, 0 unconnected"; then echo "ok    $(echo "$out" | head -1)"
  else echo "FAIL  $(echo "$out" | head -1)"; fail=1; fi
done
# the boards whose arrays the router puts in the path (spec 3a, robustness review 4); usb-port (USBLC6 beside the
# USB4085, hand-placed) and pod are not held to it and report stubs of 8.2 / 1.6 mm (2026-11-21)
esd=(); for n in hub-conn port-module; do [[ " ${boards[*]} " == *" $n "* ]] && esd+=("$n"); done
[ "${#esd[@]}" -gt 0 ] && step esd-stub "$PY" "$ROOT/tools/esd_stub.py" "${esd[@]}"
# screw seats (7.0 mm round every mounting hole, both outer layers) and antenna distance (20 mm): user, 2026-11-23
step screw-seats "$PY" "$ROOT/tools/screw_clear.py" "${boards[@]}"
step antenna "$PY" "$ROOT/tools/antenna_clear.py"
if [ "${1:-}" = "--fab" ]; then
  step fab python3 "$ROOT/tools/fab.py"
fi
[ "$fail" = 0 ] && echo "all checks passed" || echo "SOME CHECKS FAILED"
exit "$fail"
