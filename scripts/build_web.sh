#!/usr/bin/env bash
# Build the static web app into web/: the joulney wheel (loaded by Pyodide), build info with presets,
# and today's EU fuel-price snapshot (the EC site can't be fetched from browsers).
set -euo pipefail
cd "$(dirname "$0")/.."
PY=${PYTHON:-.venv/bin/python}
rm -rf web/py && mkdir -p web/py web/data
uv build --wheel --out-dir web/py >/dev/null
WHEEL=$(basename web/py/joulney-*.whl)
"$PY" - "$WHEEL" <<'PYEOF'
import json, subprocess, sys
from joulney import __version__
from joulney.presets import PRESETS
from joulney.providers.community import bundled
sha = subprocess.run(["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True).stdout.strip()
subs = [{"id": s.get("id", s["name"]), "name": s["name"], "brands": s.get("brands", []),
         "not_for_brands": s.get("not_for_brands", [])} for s in bundled("subscriptions.json")["plans"]]
json.dump({"wheel": sys.argv[1], "version": __version__, "commit": sha, "presets": PRESETS, "subscriptions": subs},
          open("web/py/build.json", "w"))
PYEOF
"$PY" -m joulney.cli fuel-snapshot web/data/fuel.json
# Polish charger register (power + ad-hoc prices); skipped without EIPA_URL_TEMPLATE. A failed download must
# not block the deploy – the planner then falls back to OpenStreetMap.
if [ -n "${REUSE_EIPA_FROM:-}" ] && curl -fsSL "$REUSE_EIPA_FROM" -o web/data/eipa.json; then
  echo "EIPA snapshot reused from $REUSE_EIPA_FROM"
else
  "$PY" -m joulney.cli eipa-snapshot web/data/eipa.json || echo "EIPA snapshot failed – deploying without it" >&2
fi
# Italian station prices (the ministry's files cannot be read from a browser); without them Italy uses the
# national average.
"$PY" -m joulney.cli station-snapshot web/data/stations || echo "Station snapshot failed – deploying without it" >&2
# Day-ahead electricity prices (dynamic home tariffs outside Poland); Energy-Charts does not answer browsers.
"$PY" -m joulney.cli market-snapshot web/data/market.json || echo "Market price snapshot failed – deploying without it" >&2
echo "web/ ready: $WHEEL"
