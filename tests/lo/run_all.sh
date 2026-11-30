#!/usr/bin/env bash
# Integrationstest in einem echten LibreOffice (Linux mit Xvfb).
# Baut die Erweiterung, installiert sie in ein frisches Profil, startet einen
# lokalen Schein-KI-Server und spielt Writer-, Calc- und Einstellungs-Szenarien
# durch. Nicht als root ausführen (unopkg verweigert das).
#
#   tests/lo/run_all.sh            # PYTHON=python3, DISPLAY_NR=87
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
ROOT="$(cd "$HERE/../.." && pwd)"
PY="${PYTHON:-python3}"
DNR="${DISPLAY_NR:-87}"
WORK="$(mktemp -d)"
PROFILE="$WORK/profile"
UI="-env:UserInstallation=file://$PROFILE"
export FAKE_LOG="$WORK/fake_requests.jsonl"
PIDS=()
cleanup() { for p in "${PIDS[@]}"; do kill "$p" 2>/dev/null || true; done; rm -rf "$WORK"; }
trap cleanup EXIT

OXT="$("$PY" "$ROOT/build.py")"
(cd "$HERE/harness" && "$PY" -c "
import zipfile
z = zipfile.ZipFile('$WORK/harness.oxt', 'w')
for f in ('harness.py', 'description.xml', 'META-INF/manifest.xml'):
    z.write(f)
z.close()")
unopkg add "$OXT" "$UI" >/dev/null 2>&1
unopkg add "$WORK/harness.oxt" "$UI" 2>&1 | grep -i -E "error|fehler" && exit 1 || true
unopkg list "$UI" 2>/dev/null | grep testharness >/dev/null || { echo "Test-Erweiterung nicht installiert"; exit 1; }
mkdir -p "$PROFILE/user/ki-sidebar"
cat > "$PROFILE/user/ki-sidebar/config.json" <<'JSON'
{"active_provider": "eigener1",
 "custom_providers": [{"id": "eigener1", "name": "Test-Server", "type": "openai",
   "base_url": "http://127.0.0.1:8765/v1", "needs_key": true, "models": ["fake-1"],
   "model": "fake-1", "hint": "Test", "custom": true}]}
JSON

"$PY" "$HERE/fake_llm.py" & PIDS+=($!)
Xvfb ":$DNR" -screen 0 1400x900x24 >/dev/null 2>&1 & PIDS+=($!)
sleep 1
DISPLAY=":$DNR" SAL_USE_VCLPLUGIN=gen soffice "$UI" --norestore --nologo --nodefault \
  --accept="socket,host=localhost,port=2002;urp;" >/dev/null 2>&1 & PIDS+=($!)

cd "$HERE"
"$PY" open_doc.py writer
"$PY" run.py scenario_writer.py
"$PY" run.py scenario_settings.py
"$PY" open_doc.py calc
"$PY" run.py scenario_calc.py
echo "Alle LibreOffice-Integrationstests bestanden."
