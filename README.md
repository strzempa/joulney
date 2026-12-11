# Joulney

**Joule + journey.** An open-source trip cost & logistics planner that compares an EV with a combustion car (or
any number of vehicles) *before* you leave: energy and fuel, tolls, weather, charging stops, the night at the
destination and the idle-fee traps of public chargers. It answers the question a navigation app can't:

> “Choosing the Tesla saves you 182 zł compared with the Octavia, but adds 41 min to the trip.”

🇵🇱 *Joulney to otwartoźródłowy planer kosztów i logistyki podróży: porównuje EV z autem spalinowym (i dowolną
liczbą innych aut), liczy energię/paliwo, opłaty drogowe, pogodę, postoje na ładowanie, noc u celu (Sentry,
mróz, „zamrożona” pojemność) i pułapki opłat postojowych. Wizja produktu: [docs/vision.pl.md](docs/vision.pl.md).*

## What it does

- **Total trip cost per vehicle** – energy bought at home (refill to the starting level), en route, at the
  destination, plus tolls/vignettes; round trips and one-way.
- **Your car's figures** – for a combustion car pick the fuel (Pb95, Pb98, diesel, LPG) and enter its average
  trip consumption (`avg_consumption_l_100km`, read as the figure at ~110 km/h; speed, frost and rain are
  added on top) and tank size.
- **Plug-in hybrids (PHEV)** – presets for popular models (RAV4, Golf / Passat eHybrid, Superb iV,
  Outlander, Sportage, 330e, C 300 e) or your own (`type = "phev"`: usable battery, kWh/100 km on electricity,
  l/100 km as a hybrid, electric top speed, AC/DC limits). You choose where it may charge (`charging`: `home`,
  `dest_ac` – during a stay, at the destination or a hotel, `dest_dc`, `route_dc` – a DC stop when it pays); the
  battery goes where it saves the most fuel (the plan says where to drive in EV and where in Hold mode), a
  charger near the destination is found for you, charging that does not pay is left out and said so, and the
  report compares every way to charge with not charging at all – km on electricity and on fuel per leg.
- **Multi-stop trips** – add stops on the way (`[[trip.stops]]`, or “+ Add a stop” in the web app), e.g.
  Kraków → Poznań → Berlin → home, each with its own departure time and an optional charger for the night;
  how full to arrive at each stop is chosen together with the charging there and on the following legs.
- **Route variants** – fastest vs avoiding toll roads (e.g. paid A2 vs free S5/A4), each with its own tolls,
  time, chargers and consumption.
- **Physics-based consumption** – speed profile from the route, elevation, temperature, rain, cabin heating
  (heat pump vs resistive), cold-battery charging speed, preconditioning.
- **Breaks you would take anyway** – every car gets a 15 min break every 2 h of driving (`break_every_h`,
  `break_min` in `[trip]`; 0 = none). A charging or fuel stop counts as the break – a short one is stretched
  to 15 min – so an EV is not charged for time a petrol driver would spend on coffee anyway. Stops and
  breaks around lunchtime are pointed out.
- **Wind** – the forecast wind (speed and direction, Open-Meteo) against the direction of travel on every
  stretch changes consumption, so stops and costs too: drag goes with the square of the air speed, and each
  vehicle's own speed table gives how much of its consumption is drag (no new vehicle data). A summary per leg,
  e.g. "~14 km/h headwind – ID.4 +7% (+6.3 kWh)". Beyond the 16-day forecast the wind is left out (last
  year's wind on the same date is chance) and the report says so. When leaving up to 3 h earlier or 4 h later
  (between 05:00 and 22:00, within the forecast) misses a clear amount of headwind, the leg says so – “less wind:
  leave Mon 11:00 instead of 07:00 – 5 instead of 45 km/h headwind; Model Y −17.7 kWh (~44 zł), arriving 4 h
  later” – valued at what each vehicle pays for energy on that leg; the first leg's goes into the checklist.
- **Roof box, bikes, trailer, caravan** – what the trip carries outside the car has its own air drag and mass
  (a caravan about doubles consumption; two bikes on the roof add a third at motorway speed), so EV range,
  stops and fuel change with it. With a trailer each country's towing speed limits apply (TCS map, May 2026),
  every charging stop gets 10 min to unhitch, Switzerland's second vignette is counted and the report says
  where tolls charge a higher class or the trailer needs its own vignette. With a load on the roof the plan
  keeps to 130 km/h.
- **Hotels with a charger where you stay** – for every place the trip spends a night (the destination,
  unless you come back the same day, and stops left on a later day) up to five hotels within 5 km with a
  charging station next to them (OpenStreetMap), the closest first. Add the one you pick as the destination
  charger and the plan counts charging overnight.
- **Dynamic home tariff** – with a tariff that follows the day-ahead market (Tibber, Octopus Agile,
  Pstryk…) the car charges at home in the cheapest hours of the day before you leave: the plan prices that
  energy at their average, not at a flat rate, and the checklist names the hours (e.g. “Fri 01:00–05:00,
  0.31 €/kWh on average”). Prices are the origin's bidding zone (countries split into zones by rough borders:
  Denmark, Sweden, Norway, Italy) plus your fees and margin per kWh and the country's VAT; Poland uses PSE's RCE,
  which Polish dynamic tariffs follow. Tomorrow's prices are published around 13:00 CET – before that, and for
  later departures, the typical day of the last week. In Home Assistant a price sensor that carries the day's
  prices (Nord Pool, ENTSO-e, EPEX Spot integrations) is used hour by hour.
- **Cheaper hours at public chargers** – operators' time-of-day prices from community data (e.g. Budimex
  Mobility's night tariff on working days, Tesla's off-peak) are charged at the moment you plug in; the stop
  says when it already uses the cheaper hours, or when they start within the hour and whether waiting pays.
- **Charging at the destination, found for you** – when no destination charger is given, the closest AC
  posts (and a DC site) within a 1 km walk (OpenStreetMap, EIPA) are tried: every EV is planned again as if
  it charged there during the stay, and the report compares cost, time and stops with the plan that does not
  – when to plug in and unplug, the level you leave with, the best choice. In the web app "Use this charger"
  puts it into the form and plans again.
- **Navigation and sharing** – every vehicle's plan (and its variant with a night) out of Joulney: a Google
  Maps link per leg with the stops as waypoints (9 per link; a longer leg gets more links), Apple Maps and Waze
  links to each next stop (their links take no waypoints), a GPX file (stops, breaks, the route and the road
  as a track) for OsmAnd, Organic Maps, Garmin or the car, a calendar (.ics) with the drives, stops and night,
  and a schedule to paste into a chat with a link to the plan – which, opened, plans the same trip right
  away. CLI: `joulney plan trip.toml --export DIR`.
- **Hotel links and room prices** – every hotel (on the way and where you stay) links to its website (when
  OpenStreetMap has it), a Booking.com search with the stay's dates filled in, and the map. There is no open
  source of live room prices, so the price is a rough range per night by stars and country from
  `data/hotel_prices.json` (send PRs), clearly marked as an estimate and never added to the driving cost.
- **Queues at peak times** – there is no open live occupancy data, so the holiday calendar of the country
  each charger is in (long weekends with bridge days, the weekends school holidays start and end in many of its
  regions, summer weekends, other school breaks, the days before Christmas, Friday afternoons) is combined with
  the site's size (charging points from OSM / EIPA) and whether it sits at the motorway. Your home country's
  peaks count one level lower abroad, and the stop says whose holidays they are (“the day before a long
  weekend, Germany”). Public and school holidays of 31 European countries come from OpenHolidays, as the share
  of regions (Länder, cantons, voivodeships) off on each day; years not published yet fall back to fixed rules. A charging stop at such a time gets the expected wait (e.g. ~20–55 min at a
  2-point motorway site the day before a long weekend) and, where one exists within 30 km, a quieter site
  where queue, detour and charging together take at least 10 min less – if its extra cost is worth it. The
  plan itself does not change.
- **A night on the way** – when a day's leg takes more than 9 h (stops and breaks included) or ends after
  22:00 (`night_after_h`, `night_if_arrive_after` in `[trip]`; 0 / "" = never), Joulney cuts the leg into as
  many days as it takes for none to be longer (up to 4 nights), looks for a hotel at every cut and plans the
  whole trip again with those nights: the hotel's charger for the night, leaving at 08:00 (at least 8 h after
  arriving). When a car charges overnight, hotels with a charger (OpenStreetMap: a hotel or motel with a
  charging station within 250 m) come first; among hotels about as well placed (within 25 km) the cheaper
  room wins – for combustion cars only the price and the place count. For every vehicle it shows the cost
  against driving through, the driving time of every day, stops on the way and the level when leaving each
  hotel. The hotel price is a rough estimate and is not included.
- **Prices in other countries** – fuel is bought where it is cheaper: a combustion car fills up before a
  dearer country, or buys only enough to reach a cheaper one or home (national averages from the EU Oil
  Bulletin; each extra stop has to pay for its time). An EV may charge up to its DC limit before a country
  where charging typically costs more, and only enough for the next charger when that one is cheaper. A
  short table lists fuel and typical DC prices per country on the route, and the strategy says why a stop
  buys as much as it does. DC defaults for 27 countries live in `src/joulney/data/charging_tariffs.json`.
- **Prices at real stations (Austria, France, Italy, Germany)** – where every station's price is published
  (E-Control, prix-carburants, MIMIT, Tankerkönig), a refuelling stop is a named station with its latest price,
  how far off the route it is and
  the minutes to get there; the plan buys where price and detour together come out cheapest (a few cents a
  litre do not pay for leaving the motorway; twenty do), skips stations closed at that hour and lists two or
  three others nearby with what they would cost for that fill. Elsewhere the national average is used.
  Italy's daily files are copied by GitHub Pages into 1° tiles (`joulney station-snapshot`); Germany needs your
  own free [Tankerkönig](https://creativecommons.tankerkoenig.de) key – `TANKERKOENIG_API_KEY` for the CLI, or
  the trip settings in the web app, where it stays in your browser and never goes into a shared link.
- **Up to what charging price is the EV cheaper?** – under the verdict: the average price at chargers on the
  way at which the EV costs as much as the cheapest combustion car on the same route (same stops, everything
  else unchanged), next to today's average.
- **Will I make it?** – the recommended plan is driven again in worse conditions than forecast (5°C colder,
  +10% consumption for headwind and wet roads, chargers 25% slower, a 10 min queue at every stop) with the same
  stops and charge-to levels. It says how low the battery gets and where, and if that is under 5% – which stop to
  charge to how much more; stops without a plan B are counted too.
- **Subscriptions and charging cards, at home and abroad** – tick the ones you have (`subscriptions =
  ["ionity-power"]`, or “Already have a charging subscription or card?” in the web app, or the vehicle's
  options in Home Assistant) and the plan pays with them wherever they are cheaper than paying on the spot;
  every stop says what to pay with (“0.41 €/kWh with IONITY Power”). For the others the trip is planned again as
  if you had the plan and compared, the fee for the minimum term included (most can be cancelled after a month):
  IONITY Motion / Power, Tesla membership, Fastned Gold, Allego Plus, EnBW mobility+, Aral pulse, Electra+,
  AtlanteGo, Zunder, GreenWay and car-brand plans at IONITY (VW We Charge, Kia, Hyundai, BMW, Polestar). Prices
  are per country, also at partner networks and as discounts, and the fee is the one of your home country.
  `joulney subscriptions` lists the ids. Prices live in `src/joulney/data/subscriptions.json` (community data
  with sources – PRs welcome); ad-hoc IONITY, Fastned and Allego prices per country in `charging_tariffs.json`.
- **Plan B for every charging stop** – the nearest other charging site (not just another stall) within
  60 route km that the car reaches from the level it arrives with (keeping ≥ 3%), ahead or back along the
  route, with power, price and the arrival level; when there is none the plan warns. Shown in the strategy,
  the checklist and as grey markers on the map.
- **Cold start and garage** – a car that stood in the cold spends energy warming the cabin and the pack in
  the first minutes; tick "leaving from a garage" (`start_in_garage = true`, `garage_temp_c = 8`) and it
  starts warmer. Nights at the destination use the stay's own parking setting. The speed advice also shows
  the most economical cruising speed (90–130 km/h) with what it saves and how much longer it takes.
- **Other ways to charge** – next to the recommended plan, every EV gets the cheapest, the fastest and the
  fewest-stops plan, plus plans on the networks with the most chargers along the route (Superchargers first
  for a Tesla), each with its cost, time and stops; near-identical plans are merged. In the web app a click
  on a row shows its stops on the map.
- **Speed advice** – motorways and expressways are driven at your cruising speed (legal limits from the map
  apply), so driving fast costs what it really does; for an EV the planner re-runs each leg at 90–130 km/h
  (below your limit) and suggests a lower cruise-control limit when, at that day's temperature, it saves enough
  (often a whole charging stop) to be worth the extra minutes – an hour longer behind the wheel counts as at
  least 60 zł. In the web app “How fast to drive” shows every limit side by side (time with stops, cost,
  consumption, the difference to your limit); a click plans the whole trip at that limit.
- **Charging strategy** – picks real fast chargers along the route (OpenStreetMap), charges only as much as
  needed on the last stop (“to 22 %, not to 100 %”), shows SoC on arrival.
- **Network choice** – e.g. Superchargers only for a Tesla (`charging_networks = ["tesla"]`, a checkbox in
  the web app); where the network alone can't get you there with your arrival buffer, the plan adds as few
  other stops as possible and says so. Tesla owner pricing is applied automatically.
- **Night at the destination** – vampire drain, Sentry Mode on/off, garage vs outdoors, reversible cold
  capacity loss; decides between AC overnight, no charging, or DC on the way back.
- **Idle-fee trap detection** – models fees billed from session start vs after charging completes, free night
  windows and caps; finds *when to plug in and unplug* and warns e.g. that 17:00→09:00 on a city post costs
  6 h of blocking fees (18–22 and 07–09) even though nights are free – and that throttling the car doesn't help.
- **Checklist** – what to do before leaving, on the road, overnight and before returning.
- **Home Assistant** – vehicles and trips as config subentries, sensors for cost/time/SoC/verdict, a
  `joulney.plan_trip` action with a full response, live SoC and electricity price from your entities, and
  `joulney.send_to_car` to put the next charger or every stop into a Tesla's navigation.
- **Send to car** – in the web app every stop and the destination open the phone's share sheet: pick the car
  maker's app (Tesla, BMW, Mercedes, VW, Hyundai…) or a maps app. Send the first charger first, so the car warms
  its battery on the way.

## Use it in the browser

**[strzempa.github.io/joulney](https://strzempa.github.io/joulney/)** – an installable web app (PWA) for desktop
and phone. The same Python engine runs inside your browser via [Pyodide](https://pyodide.org); there is no
backend, no account and no tracking. Your trip stays on your device – only the requests to the public data
services below leave it. The first start downloads the engine (~10 MB, cached afterwards).

Planning is a short guided flow – route, dates, cars, the stay, a summary – one question per step, with quick
picks for the dates (“Saturday morning”, “after a week”) and address fields that suggest real places as you type
(OpenStreetMap via Photon). A picked place carries its coordinates, so the engine never guesses which “Legnicka”
you meant; the origin's country also sets the currency. A returning visit or a shared link opens at the summary.
A small map under the places shows what is picked (A, numbered stops, B); a click on it sets the start, then the
destination (named by the street address right there, else the nearest town), and a marker can be dragged.
“Save trip” keeps the whole form under a name in your browser (nothing leaves it); “Saved trips” above the steps
opens one at the summary, to plan again with today's prices and weather. A date that has passed moves forward by
whole weeks – same weekday and time – and the summary says so.

## Live data sources

Everything is fetched at runtime; nothing is hard-coded in the engine.

| Data | Source | Key needed |
|---|---|---|
| Geocoding | OpenStreetMap **Nominatim**; in the web app, address suggestions from **Photon** (komoot) | no |
| Route, time, toll flags, elevation, countries on the route | **Valhalla** (FOSSGIS public server) | no |
| Weather along the route & overnight | **Open-Meteo** forecast (≤16 days), archive as proxy beyond | no |
| Fuel prices per country (Pb95, ON, LPG) | **EC Weekly Oil Bulletin** (national averages incl. taxes); the web app reads a daily snapshot of it, because the EC site blocks browser requests | no |
| Speed limits with a trailer | **TCS** "Sicher unterwegs" map (May 2026), bundled in `src/joulney/data/towing_limits.json` | no |
| Fuel prices at each station (AT, FR, IT, DE) | **E-Control** Spritpreisrechner, **prix-carburants** (data.economie.gouv.fr), **MIMIT** Osservaprezzi carburanti (IODL 2.0, daily copy), **Tankerkönig** (MTS-K, CC BY 4.0) | Germany: your own free key |
| Exchange rates | **NBP** table A | no |
| Dynamic electricity price (PL) | **PSE RCE** (15-min market price) + your adders | no |
| Day-ahead electricity prices (other countries) | **[Energy-Charts](https://energy-charts.info)** (Fraunhofer ISE; ENTSO-E / SMARD data) – the web app reads a copy of the 14 zones published under CC BY 4.0, refreshed after the midday auction; the CLI and Home Assistant ask for any zone | no |
| Public and school holidays (queues at peak times) | **[OpenHolidays API](https://www.openholidaysapi.org)** (ODbL 1.0), a copy in `src/joulney/data/holidays.json` refreshed with `joulney holidays-snapshot` | no |
| Fast chargers along the route | OpenStreetMap **Overpass** (all mirrors at once, merged) | no |
| Polish chargers: registered power and ad-hoc prices | **EIPA** register (Urząd Dozoru Technicznego), as a daily snapshot | free account |
| Tolls, vignettes, charging price hints | community files in this repo (`src/joulney/data/*.json`), fetched from GitHub with a bundled fallback | no |

**Honest limitations.** There is no free, open, pan-European API for ad-hoc charging prices or for road tolls.
Joulney therefore keeps them in community-maintained JSON files (with source URL and verification date for every
entry), fetched from the repository at runtime so updates reach everyone without a release. Prices marked
`estimate` are shown with a warning – override them in your trip file (your destination charger, your
operator’s app price) and please contribute corrections. Paid providers (e.g. TollGuru, OCPI hubs) can be added
as optional providers.

## Quick start (CLI)

```bash
uv venv && uv pip install -e '.[dev]'
.venv/bin/joulney presets
.venv/bin/joulney plan examples/poznan-berlin-winter.toml          # Polish report
.venv/bin/joulney plan examples/poznan-berlin-winter.toml --lang en --json
```

A trip file is plain TOML – see [examples/poznan-berlin-winter.toml](examples/poznan-berlin-winter.toml):
origin/destination (address or lat/lon), departure and return times, route variants, the stay (parking,
Sentry, destination chargers with tariffs and idle-fee rules) and vehicles (presets or full profiles:
battery, consumption table per speed, charging curve, AC limit, home tariff with time windows or day-ahead prices –
`home_tariff = { source = "market", adder = 0.15 }`, optionally `zone`, `vat`, `currency`;
plug-in hybrids with `type = "phev"` and `charging = ["home", "dest_ac", "dest_dc", "route_dc"]`).

## Home Assistant

> The manifest requires the `joulney` package from PyPI, so publish it (`uv build && uv publish`) before
> installing the integration in a real Home Assistant.

Install via HACS as a custom repository (`https://github.com/strzempa/joulney`, category *Integration*) or copy
`custom_components/joulney` into your config directory.

1. *Settings → Devices & services → Add integration → Joulney* – home location defaults to your HA home zone;
   optionally pick an electricity-price sensor (e.g. Tibber/Nord Pool/PSE) used as your home tariff.
2. On the integration, **Add vehicle** – choose a preset, optionally link a battery-level sensor (Tesla, Kia,
   VW…) so plans start from the real SoC.
3. **Add trip** – destination, departure/return, parking, Sentry, destination charger tariff & idle fees.
   Each trip gets sensors: recommended vehicle, savings, and per vehicle total cost, total time, arrival SoC
   and morning SoC (full strategy & checklist in attributes). Refreshed hourly as forecasts change.
4. Automations/scripts: `joulney.plan_trip` returns the whole plan as response data.
   `joulney.send_to_car` sends a trip's next stop (a charger first, so the car preconditions its battery), its
   destination or every stop still ahead to a Tesla from the Tesla Fleet or Teslemetry integration. Tesla Fleet
   takes one place at a time; Teslemetry takes every stop in order.
5. Dashboard: **Add card → Joulney trip** (it ships with the integration, no extra resource to add) and pick the
   trip's *Recommendation* sensor. One lane per car and route: total cost, time and stops, with the cheapest and
   fastest marked and the verdict above. Tap it for the sensor's details. In YAML:

```yaml
type: custom:joulney-card
entity: sensor.berlin_recommendation
title: Weekend in Berlin   # optional, instead of the route
show_verdict: true         # optional
```


```yaml
action: joulney.plan_trip
data:
  destination: "Alexanderplatz, Berlin"
  depart: "2026-12-12 08:00"
  return_depart: "2026-12-13 10:00"
response_variable: plan
```

```yaml
action: joulney.send_to_car
data:
  trip: Berlin            # the trip's name in Joulney
  car: <device id>        # the Tesla from Tesla Fleet or Teslemetry
  target: next_stop       # next_stop | destination | all_stops (Teslemetry only)
```

## Development

```bash
.venv/bin/pytest            # unit tests (offline)
.venv/bin/pytest -m live    # hits the real public APIs
.venv/bin/ruff check .
# Home Assistant integration tests (separate venv)
uv venv .venv-ha && uv pip install --python .venv-ha/bin/python pytest-homeassistant-custom-component -e .
.venv-ha/bin/pytest tests_ha -o addopts=""
```

### EIPA (Polish charger register)

Every public charger in Poland is registered in EIPA with its power, and operators publish the price for customers
without a contract – far better than OpenStreetMap, which often lacks the power or even the socket type. Downloads
need a free account and are rate-limited, so the browser cannot ask EIPA directly: `joulney eipa-snapshot` builds a
compact list of DC stations, the Pages workflow refreshes it daily, and the planner merges it with OpenStreetMap
(EIPA wins where both describe the same site). Without the snapshot the planner simply uses OpenStreetMap.

To enable it: register at <https://eipa.udt.gov.pl/reader/register>, then add the download address from the
account e-mail as the repository secret `EIPA_URL_TEMPLATE`, with `{name}` in place of the file name
(`dictionary`, `operator`, `pool`, `station`, `point`, `dynamic`). If the downloads need extra request headers,
add them as JSON in the secret `EIPA_HEADERS`. The daily run also keeps the account alive (EIPA deletes accounts
with no downloads for 30 days). Locally: `EIPA_URL_TEMPLATE=… joulney eipa-snapshot web/data/eipa.json`, or
`--from-dir` with already downloaded files. The CLI reads the published snapshot by default (`--eipa-snapshot ""`
turns it off). Format of the register files: <https://eipa.udt.gov.pl/reader/docs>.

Web app: `./scripts/build_web.sh` builds the wheel and the fuel snapshot into `web/`, then serve it with
`python3 -m http.server -d web 8765`. `.github/workflows/pages.yml` deploys it on every push to `main` and
daily (fresh fuel prices).

Layout: `src/joulney/providers` (I/O – one module per data source), `src/joulney/engine` (pure simulation:
physics, charging, legs, stay), `planner.py` (orchestration), `report.py` (pl/en text + JSON),
`http.py` (transport: aiohttp for CLI/Home Assistant, `web.py` uses the browser's `fetch`), `web/` (PWA),
`custom_components/joulney` (Home Assistant). Be gentle with the free public services: responses are cached
(`~/.cache/joulney`) and requests are rate limited per host.

## Support

Joulney is free and has no ads. If it saved you money or a nasty idle-fee surprise on your trip, you can buy me a coffee:

[![Buy me a coffee on Ko-fi](https://img.shields.io/badge/Ko--fi-Buy%20me%20a%20coffee-FF5E5B?logo=ko-fi&logoColor=white)](https://ko-fi.com/strzempa)
[![Sponsor on GitHub](https://img.shields.io/badge/GitHub%20Sponsors-%E2%9D%A4-db61a2?logo=githubsponsors&logoColor=white)](https://github.com/sponsors/strzempa)

## License

MIT
