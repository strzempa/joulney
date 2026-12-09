# Roadmap / status

Mapping of the product vision ([vision.pl.md](vision.pl.md)) to the implementation.

## Done (v0.1)

- Trip input: origin/destination (address or coordinates), start level, one-way / round trip with exact times,
  route variants `fastest` / `no_tolls`, max cruising speed.
- Multi-vehicle comparison: EV (net battery, consumption per speed, charging curve, AC limit, home tariff with
  time windows or PSE dynamic, standby & Sentry draw) and ICE (fuel type, tank, consumption per speed).
- Live data: Valhalla route + elevation + toll flags, Open-Meteo weather, EU Oil Bulletin fuel prices, NBP FX,
  PSE RCE, OSM chargers via Overpass, community tolls/vignettes/charging prices fetched from the repository.
- Engine: per-segment energy (speed, temperature, rain, HVAC, elevation), cold DC charging, preconditioning,
  minimal-stop charging with "only what you need" on the last stop, optimisation of arrival SoC jointly with
  the destination decision, overnight drain with/without Sentry, reversible cold capacity, AC-overnight vs
  no-charge vs DC-on-the-way-back, idle-fee rules (session start / charge complete, free windows, caps) with
  plug-in/unplug time optimisation and trap warnings.
- Output: verdict, per-route verdicts, comparison table, step-by-step strategy, checklist; pl/en; JSON.
- Home Assistant: config entry + vehicle/trip subentries, hourly re-planning, sensors, `joulney.plan_trip`.

## Next

- Destination chargers from OSM near the hotel (AC posts & DC on the outbound route) as automatic candidates,
  with "closer to the hotel vs faster on the exit road" comparison.
- Weekday/time-of-day tariffs for public operators in community data (peak/off-peak, Sunday morning).
- Charger choice by price as well as power (cheapest feasible plan, not only fewest stops).
- Optional providers with API keys: Open Charge Map, TollGuru, OCPI price feeds, Tankerkönig / E-Control /
  prix-carburants (station-level fuel prices), ENTSO-E day-ahead prices for other countries.
- Calibration from history: fit consumption tables from Home Assistant / TeslaMate data.
- Hybrids/PHEV, trailers, payload, wind direction along the route.
- Web UI (static page calling the library via Pyodide or a small API) and a Lovelace card.
- Publish `joulney` to PyPI (required by the Home Assistant manifest) and submit to HACS default.
