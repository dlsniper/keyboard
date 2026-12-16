#!/usr/bin/env bash
# Place, route and check one hub board, again and again until the DRC (hub-conn, port-module: and the ESD stub check) is clean (the autorouter's result differs
# from run to run). Usage: [PASSES=25] tools/route_hub.sh hub-conn [tries, default 3]      KiCad must be closed.
# Boards: hub-core, battery, hub-conn, chain-cap (placed by pcb_hub.py), port-module (pcb_port.py), pod, pod-power, hub-radio (pcb_pod.py). Failed tries are kept in build/route/<board>/.
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
PY=/Applications/KiCad/KiCad.app/Contents/Frameworks/Python.framework/Versions/Current/bin/python3
m="$1"
mkdir -p "$ROOT/build/route/$m"
for try in $(seq 1 "${2:-3}"); do
  case "$m" in port-module) place=pcb_port.py ;; pod|pod-power|hub-radio) place=pcb_pod.py ;; *) place=pcb_hub.py ;; esac
  "$PY" "$ROOT/tools/$place" --force "$m" 2>&1 | grep ERROR
  "$PY" "$ROOT/tools/route_hub.py" "$m" --passes "${PASSES:-25}" 2>&1 | grep -E "WARNING|no room|finish|tidy|corners|^$m:"
  "$PY" "$ROOT/tools/silk_keys.py" "$m" 2>&1 | grep "^$m"
  out="$(OPEN=10 "$ROOT/tools/pcb_check.sh" "$m")"
  echo "try $try: $out" | cut -c1-900
  if echo "$out" | head -1 | grep -q ": 0 errors, 0 parity, 0 unconnected"; then
    case "$m" in hub-conn|port-module) ;; *) exit 0 ;; esac     # these two also need every ESD array in the path
    if "$PY" "$ROOT/tools/esd_stub.py" --max 2.0 "$m" 2>/dev/null | grep -- "<-- stub"; then echo "try $try: ESD stub over 2 mm"; else exit 0; fi
  fi
  cp "$ROOT/hardware/$m/$m.kicad_pcb" "$ROOT/build/route/$m/$m-try$try.kicad_pcb"
done
exit 1
