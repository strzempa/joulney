# Contributing

The most valuable contributions are **data**: tolls, vignettes and public charging prices change often and have
no open API. Edit `src/joulney/data/tolls.json` or `src/joulney/data/charging_tariffs.json`, always with a
`source` URL and the date you verified it. Installs pick up the change from `main` within 12 hours.

Code: `uv venv && uv pip install -e '.[dev]'`, then `.venv/bin/ruff check . && .venv/bin/pytest`.
Home Assistant tests run in a separate venv with `pytest-homeassistant-custom-component`:
`.venv-ha/bin/pytest tests_ha -o addopts=""`.

Keep providers (I/O) and the engine (pure functions) separate, cache responses and respect the usage
policies of the free public services (Nominatim, Overpass, Valhalla, Open-Meteo).
