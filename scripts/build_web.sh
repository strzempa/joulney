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
sha = subprocess.run(["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True).stdout.strip()
json.dump({"wheel": sys.argv[1], "version": __version__, "commit": sha, "presets": PRESETS},
          open("web/py/build.json", "w"))
PYEOF
"$PY" -m joulney.cli fuel-snapshot web/data/fuel.json
# Polish charger register (power + ad-hoc prices); skipped without EIPA_URL_TEMPLATE. A failed download must
# not block the deploy – the planner then falls back to OpenStreetMap.
"$PY" -m joulney.cli eipa-snapshot web/data/eipa.json || echo "EIPA snapshot failed – deploying without it" >&2
# Italian station prices (the ministry's files cannot be read from a browser); without them Italy uses the
# national average.
"$PY" -m joulney.cli station-snapshot web/data/stations || echo "Station snapshot failed – deploying without it" >&2
echo "web/ ready: $WHEEL"
