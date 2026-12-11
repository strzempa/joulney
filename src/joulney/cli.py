"""Command line: ``joulney plan trip.toml`` / ``joulney presets``."""

from __future__ import annotations

import argparse
import asyncio
import json
import logging
import os
import sys
from pathlib import Path

from . import __version__
from .config import ConfigError, load_trip_file
from .http import FetchError, Http
from .planner import Planner
from .presets import PRESETS
from .providers import eipa
from .providers.community import DEFAULT_BASE_URL
from .providers.fuel import OilBulletin
from .providers.stations import DEFAULT_SNAPSHOT_URL as STATION_SNAPSHOT_URL
from .report import render_text, to_dict

DEFAULT_CACHE = Path("~/.cache/joulney")


async def _plan(args: argparse.Namespace) -> int:
    trip = load_trip_file(args.trip)
    if args.lang:
        trip.lang = args.lang
    cache = None if args.no_cache else (args.cache_dir or DEFAULT_CACHE)
    async with Http(cache_dir=cache) as http:
        planner = Planner(http, community_base_url="" if args.bundled_data else DEFAULT_BASE_URL,
                          eipa_snapshot_url=args.eipa_snapshot or None,
                          station_snapshot_url=args.station_snapshot or None,
                          tankerkoenig_key=os.environ.get("TANKERKOENIG_API_KEY") or None)
        res = await planner.plan(trip)
    if args.json:
        print(json.dumps(to_dict(res), ensure_ascii=False, indent=2))
    else:
        print(render_text(res))
    if args.export:
        _write_exports(res, args.export)
    return 0


def _write_exports(res, out: Path) -> None:  # type: ignore[no-untyped-def]
    """Every vehicle's plan (and its night variant) as GPX, calendar and a schedule to send."""
    from .export import exports, night_for, slug

    out.mkdir(parents=True, exist_ok=True)
    for p in res.plans:
        variants = [(p, None, False)]
        nf = night_for(res, p)
        if nf:
            variants.append((nf[0], nf[1], True))
        for plan, opt, night in variants:
            ex = exports(res, plan, opt)
            name = slug(p, night)
            for ext, key in (("gpx", "gpx"), ("ics", "ics"), ("txt", "text")):
                path = out / f"{name}.{ext}"
                path.write_text(ex[key], encoding="utf-8", newline="")
                print(f"wrote {path}", file=sys.stderr)


async def _fuel_snapshot(out: Path) -> int:
    async with Http() as http:
        prices = await OilBulletin(http).prices()
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(prices.to_dict(), indent=1))
    print(f"fuel prices as of {prices.as_of} -> {out} ({len(prices.eur_per_litre)} countries)")
    return 0


async def _station_snapshot(out: Path) -> int:
    """Italy's daily station prices (MIMIT) as 1° tiles + an index, for the web app and the CLI."""
    from datetime import datetime

    from .providers.stations import MIMIT, parse_mimit, snapshot_rows

    async with Http() as http:
        prices = (await http.get_bytes(MIMIT + "prezzo_alle_8.csv", ttl=0)).decode("utf-8", "replace")
        registry = (await http.get_bytes(MIMIT + "anagrafica_impianti_attivi.csv", ttl=0)).decode("utf-8", "replace")
    date = prices.splitlines()[0].removeprefix("Estrazione del ").strip() if prices else ""
    stations = parse_mimit(prices, registry, datetime.now())
    if len(stations) < 1000:
        print(f"only {len(stations)} Italian stations – keeping the old snapshot", file=sys.stderr)
        return 1
    tiles = snapshot_rows(stations)
    folder = out / "it"
    folder.mkdir(parents=True, exist_ok=True)
    for key, rows in tiles.items():
        (folder / f"{key}.json").write_text(json.dumps({"schema": 1, "stations": rows}, ensure_ascii=False,
                                                       separators=(",", ":")))
    (folder / "index.json").write_text(json.dumps({"schema": 1, "date": date, "source": "MIMIT (IODL 2.0)",
                                                   "tiles": sorted(tiles)}))
    print(f"Italian station prices of {date}: {len(stations)} stations in {len(tiles)} tiles -> {folder}")
    return 0


async def _holidays_snapshot(out: Path) -> int:
    """Public and school holidays (OpenHolidays API) for the queue estimate: this year and the next two."""
    from datetime import date

    from .providers.holidays import snapshot

    async with Http() as http:
        data = await snapshot(http, date.today().year)
    if len(data["countries"]) < 10:
        print("too few countries answered – not saved", file=sys.stderr)
        return 1
    out.write_text(json.dumps(data, separators=(",", ":")) + "\n")
    print(f"holidays of {len(data['countries'])} countries -> {out}")
    return 0


async def _market_snapshot(out: Path) -> int:
    """Day-ahead prices of the bidding zones Energy-Charts publishes under CC BY 4.0, last two weeks and the
    next day, hourly – for the web app (the API does not answer browsers from other sites)."""
    from datetime import UTC, datetime, timedelta

    from .providers.electricity import ENERGY_CHARTS, OPEN_ZONES, SNAPSHOT_DAYS, parse_energy_charts, to_snapshot

    today = datetime.now(UTC).date()
    zones: dict[str, dict] = {}
    async with Http() as http:
        for i, zone in enumerate(OPEN_ZONES):
            if i:
                await asyncio.sleep(10)  # the API allows only a few requests a minute
            try:
                start, end = today - timedelta(days=SNAPSHOT_DAYS), today + timedelta(days=2)
                data = await http.get_json(ENERGY_CHARTS, {"bzn": zone, "start": start.isoformat(),
                                                           "end": end.isoformat()}, ttl=0)
            except FetchError as err:
                print(f"{zone}: {err}", file=sys.stderr)
                continue
            if not str(data.get("license_info", "")).startswith("CC BY"):
                print(f"{zone}: not openly licensed any more – left out", file=sys.stderr)
                continue
            zones[zone] = to_snapshot(parse_energy_charts(data))
    if len(zones) < len(OPEN_ZONES) // 2:
        print(f"only {len(zones)} zones – keeping the old snapshot", file=sys.stderr)
        return 1
    last = max(datetime.fromtimestamp(z["start"] + z["step"] * (len(z["eur_mwh"]) - 1), UTC) for z in zones.values())
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps({"schema": 1, "date": f"{today}", "until": last.isoformat(),
                               "source": "Energy-Charts (Fraunhofer ISE), CC BY 4.0, data: SMARD.de / ENTSO-E",
                               "zones": zones}, separators=(",", ":")))
    print(f"day-ahead prices for {len(zones)} zones until {last:%Y-%m-%d %H:%M} UTC -> {out}")
    return 0


def _eipa_snapshot(out: Path, from_dir: Path | None) -> int:
    if from_dir is not None:
        raw = {name: json.loads((from_dir / f"{name}.json").read_text("utf-8")) for name in eipa.FILES}
    else:
        template = os.environ.get("EIPA_URL_TEMPLATE", "")
        if "{name}" not in template:
            print("EIPA_URL_TEMPLATE is not set (download address from the EIPA account e-mail, with {name} in "
                  "place of the file name) – skipping the EIPA snapshot", file=sys.stderr)
            return 0
        headers = json.loads(os.environ.get("EIPA_HEADERS", "{}") or "{}")
        raw = eipa.download_raw(template, headers)
    snap = eipa.build_snapshot(raw)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(snap, ensure_ascii=False, separators=(",", ":")))
    priced = sum(1 for r in snap["stations"] if r[-1] is not None)
    print(f"EIPA {snap['generated']}: {len(snap['stations'])} DC stations, {priced} with a kWh price -> {out}")
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="joulney", description="EV vs ICE trip cost & charging strategy planner")
    ap.add_argument("--version", action="version", version=f"joulney {__version__}")
    ap.add_argument("-v", "--verbose", action="store_true")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("plan", help="plan a trip from a TOML file")
    p.add_argument("trip", type=Path)
    p.add_argument("--json", action="store_true", help="machine-readable output")
    p.add_argument("--export", type=Path, metavar="DIR",
                   help="also write every vehicle's plan as GPX, calendar (.ics) and a schedule to send (.txt)")
    p.add_argument("--lang", choices=["pl", "en"])
    p.add_argument("--cache-dir", type=Path)
    p.add_argument("--no-cache", action="store_true")
    p.add_argument("--bundled-data", action="store_true", help="do not fetch community data from GitHub")
    p.add_argument("--eipa-snapshot", default=eipa.DEFAULT_SNAPSHOT_URL, metavar="URL",
                   help="EIPA snapshot (Polish charger register); empty string = OpenStreetMap only")
    p.add_argument("--station-snapshot", default=STATION_SNAPSHOT_URL, metavar="URL",
                   help="folder of station price copies (Italy); empty string = national average there. "
                        "Germany: set TANKERKOENIG_API_KEY to your own free key")
    sub.add_parser("presets", help="list vehicle presets")
    sub.add_parser("subscriptions", help="list charging subscriptions and cards (ids for `subscriptions = [...]`)")
    ms = sub.add_parser("market-snapshot", help="save day-ahead electricity prices (open zones) as JSON (web app)")
    ms.add_argument("out", type=Path)
    hs = sub.add_parser("holidays-snapshot", help="save public and school holidays (OpenHolidays) as JSON "
                                                   "(src/joulney/data/holidays.json)")
    hs.add_argument("out", type=Path)
    ss = sub.add_parser("station-snapshot", help="save Italy's station prices (MIMIT) as JSON tiles (web app)")
    ss.add_argument("out", type=Path, help="folder, e.g. web/data/stations")
    fs = sub.add_parser("fuel-snapshot", help="save EU Oil Bulletin prices as JSON (used by the web app)")
    fs.add_argument("out", type=Path)
    es = sub.add_parser("eipa-snapshot", help="save Polish DC chargers from the EIPA register as JSON "
                                              "(needs EIPA_URL_TEMPLATE from a free EIPA account)")
    es.add_argument("out", type=Path)
    es.add_argument("--from-dir", type=Path, help="build from already downloaded register files instead")
    args = ap.parse_args(argv)
    logging.basicConfig(level=logging.DEBUG if args.verbose else logging.WARNING)
    if args.cmd == "presets":
        for key, v in PRESETS.items():
            extra = f"{v['battery_kwh']} kWh" if v["type"] == "ev" else f"{v['fuel']}, {v['tank_l']} l"
            print(f"{key:20s} {v['type']:4s} {v['name']} ({extra})")
        return 0
    if args.cmd == "subscriptions":
        from .providers.community import bundled

        for s in bundled("subscriptions.json")["plans"]:
            fee = f"{s.get('monthly_fee', 0):g} {s.get('currency', '')}/month" if s.get("monthly_fee") else "no fee"
            only = f" – only {', '.join(s['brands'])}" if s.get("brands") else ""
            print(f"{s.get('id', s['name']):24s} {s['name']} ({fee}){only}")
        return 0
    if args.cmd == "fuel-snapshot":
        return asyncio.run(_fuel_snapshot(args.out))
    if args.cmd == "eipa-snapshot":
        return _eipa_snapshot(args.out, args.from_dir)
    if args.cmd == "station-snapshot":
        return asyncio.run(_station_snapshot(args.out))
    if args.cmd == "market-snapshot":
        return asyncio.run(_market_snapshot(args.out))
    if args.cmd == "holidays-snapshot":
        return asyncio.run(_holidays_snapshot(args.out))
    try:
        return asyncio.run(_plan(args))
    except (ConfigError, FileNotFoundError) as err:
        print(f"config error: {err}", file=sys.stderr)
        return 2
    except FetchError as err:
        print(f"data source error: {err}", file=sys.stderr)
        return 3


if __name__ == "__main__":
    raise SystemExit(main())
