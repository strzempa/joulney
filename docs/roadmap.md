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
- Polish charging prices and stations from the EIPA register (daily snapshot), merged with OSM by operator.
- Charging stops chosen by price and time together (value of time), "Superchargers only" for Teslas with a
  fallback to other networks.
- Multi-stop trips (stops with their own departure times and AC chargers), round-trip tolls per leg.
- ICE: fuel type, average consumption, tank size.
- Real motorway cruising speeds from the map's speed limits; per-leg speed advice for EVs (balanced and most
  economical speed at the day's temperature).
- Other ways to charge (cheapest / fastest / fewest stops / single networks) with badges that follow the numbers.
- Cold start (cabin and pack warm-up) and leaving from a garage.
- Plan B for every charging stop (nearest reachable other site), warning when there is none.
- Charging price break-even vs the combustion car, under the verdict.
- Breaks you would take anyway (15 min every 2 h, charging and fuel stops count), lunchtime stops.
- "Will I make it?" – the plan in worse conditions, with what to charge more where.
- Queues at peak times: expected wait at charging stops and a quieter site nearby.
- Hotels with a charger next to them at the destination (and stops with a night).
- Wind from the forecast in consumption, with a per-leg summary.
- Navigation and sharing: Google / Apple / Waze links, GPX, calendar, schedule text, plan link.
- Chargers near the destination tried automatically and compared with the plan without them.
- Time-of-day prices at public chargers (e.g. a night tariff): used in the plan, a note at the stop.
- Plug-in hybrids: EV / Hold modes, charging where it pays, ways to charge compared, presets.
- Fuel prices at real stations in Austria, France, Italy and Germany (own key): price plus detour, opening hours, alternatives.
- Roof box, bikes, trailer or caravan: drag and mass, towing speed limits, unhitching at chargers, tolls.
- A night on the way for long or late days: as many nights as needed, hotels by charging and price, the trip planned again with them.
- Prices in other countries: fuel bought where it is cheaper, charging to the DC limit before a dearer country,
  per-country price table.
- Subscription advice (Poland): the trip re-planned as if you had GreenWay / IONITY / Tesla membership, compared
  with the recommended plan with one month's fee; data in `src/joulney/data/subscriptions.json`.
- Home Assistant: config entry + vehicle/trip subentries, hourly re-planning, sensors, `joulney.plan_trip`.

## Next – in this order

Ideas from EV drivers' questions (forums, trip reports) – see the research of 2026-12.

1. ~~Subscriptions~~ – done: plans you have pay in the plan (each stop says with what), others are advised;
   per-country prices abroad, partner networks and discounts, brand plans at IONITY, the home country's fee.
   Left for later: roaming card prices at any network (they vary per charger and are only in the apps),
   Mercedes, Shell and Electroverse plans (no current price list found); pre-authorisation holds dropped.
2. ~~Trailer / roof box / bikes~~ – done: drag and mass of the load, towing speed limits per country, 10 min to
   unhitch at every charger, trailer vignettes and toll classes. Left for later: chargers you can reach without
   unhitching (pull-through bays – no open data yet), each car's towing limit in the presets, prices of the
   higher toll classes.
3. ~~DC price break-even vs ICE~~ – done: under the verdict, the average en-route price at which each EV costs
   as much as the cheapest combustion car on the same route (same stops).
4. ~~Breaks you would take anyway~~ – done: 15 min every 2 h of driving for every car (a charging or fuel stop
   counts, a short one is stretched), stops around lunchtime pointed out. Moving the longest stop to lunch
   is left for later.
5. ~~"Will I make it?"~~ – done: the plan driven again 5°C colder, +10% consumption, chargers 25% slower and a
   10 min queue per stop; lowest level, where, and how much more to charge where. A charger being down is
   covered by plan B (the count of stops without one is repeated here).
6. ~~Prices in other countries~~ – done: combustion cars fill up where fuel is cheaper (or buy only enough to
   reach a cheaper country or home), EVs charge to the DC limit before a dearer country; per-country price
   table and the reason at each stop. DC defaults for 27 countries (Eleport report, October 2026). Left for
   later: roaming prices per card/app, subscriptions abroad, peak/off-peak tariffs abroad.
7. ~~Long trips with a night on the way~~ – done: over 9 h a day or arriving after 22:00 → a hotel with a
   charger halfway (OSM), the trip planned again with that night, compared per vehicle; since 2026-12 as many
   nights per leg as it takes (up to 4) and hotels chosen by charging, place and estimated room price.
   Left for later: real hotel prices (no open source), return stops in the configuration.
8. ~~Peak-time queues~~ – done: a Polish peak calendar (long weekends, Christmas, summer, winter holidays,
   Friday afternoons) with the site's size and motorway location gives the expected wait at a charging stop,
   and a quieter site nearby when it saves time worth its cost. Since then: the calendar of the country each
   charger is in (31 countries, public and school holidays from OpenHolidays by share of regions), the home
   country's one level lower abroad. Left for later: community data on known busy sites, live occupancy where an
   operator publishes it openly (AFIR dynamic data sits behind national access points that need an account).
9. ~~Wind~~ – done: forecast wind against the direction of travel on every stretch, in consumption, stops and
   costs (drag from each vehicle's speed table), with a per-leg summary; left out beyond the forecast. A departure
   hour with less headwind (−3 h to +4 h, wind only, valued per vehicle) per leg and in the checklist. Left for
   later: crosswind drag, gusts.
10. ~~Export~~ – done: Google Maps links with the stops as waypoints, Apple Maps / Waze links per hop, GPX,
    calendar (.ics), a schedule to send and a plan link that plans the trip when opened. Send to car: each stop
    into the phone's share sheet (the car maker's app takes it from there) and `joulney.send_to_car` in Home
    Assistant (Tesla Fleet: one place, Teslemetry: every stop). Left for later: ABRP (its links take no
    waypoints), live position sharing.

Later:

- ~~Destination chargers from OSM near the hotel~~ – done: AC posts and a DC site within a 1 km walk tried
  automatically, each EV re-planned with it and compared with the plan without; "Use this charger" in the web
  app. Left for later: charging at the hotel's own charger for guests (needs hotel data), parking fees.
- ~~Weekday/time-of-day tariffs for public operators~~ – done: windows with days in community data (Budimex
  Mobility night tariff, Tesla), priced at the moment of charging, with a note at the stop (cheaper hours used,
  or starting within the hour and whether waiting pays). Left for later: public holidays in windows, more
  operators as they publish fixed hours (send PRs with sources), dynamic ad-hoc prices.
- ~~Station-level fuel prices~~ – done for Austria (E-Control), France (prix-carburants), Italy (MIMIT, a daily
  copy in 1° tiles) and Germany (Tankerkönig with the user's own key): the refuelling plan picks real stations by
  price plus detour, checks opening hours where published and shows alternatives nearby. Left for later: Spain
  (the ministry's service answers 503 to requests from abroad), Slovenia and Croatia (no open data), the
  stations on the map with their prices.
- ~~Day-ahead prices for other countries~~ – done: Energy-Charts (ENTSO-E data, no key) per bidding zone, home
  charging in the cheapest hours before departure, Home Assistant price sensors with the day's prices.
- Optional providers with API keys: Open Charge Map, TollGuru, OCPI price feeds.
- Calibration from history: fit consumption tables from Home Assistant / TeslaMate data.
- ~~Plug-in hybrids~~ – done: battery spent where it saves the most fuel (EV / Hold modes), charging at home,
  during stays (AC / DC, nearby chargers found), DC on the way when it pays, every way to charge compared,
  presets. Left for later: full hybrids without a plug (a preset with a low consumption table works today),
  blended mode at high power, engine heating in hard frost, payload.
- ~~Map in the wizard~~ – done: the route step shows the picked places, a click sets the start / destination,
  markers can be dragged (Photon reverse lookup).
- ~~Saved trips~~ – done (web app): named copies of the form in the browser, opened at the summary, past dates
  moved forward by whole weeks; delete with undo. Left for later: sync between devices (the plan link covers it).
- ~~Web UI~~ – done: PWA on GitHub Pages (Pyodide). ~~Lovelace card~~ – done: ships with the integration (`custom:joulney-card`).
- Publish `joulney` to PyPI (required by the Home Assistant manifest) and submit to HACS default.
