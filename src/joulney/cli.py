"""Command line: ``joulney plan trip.toml`` / ``joulney presets``."""

from __future__ import annotations

import argparse
import asyncio
import json
import logging
import sys
from pathlib import Path

from . import __version__
from .config import ConfigError, load_trip_file
from .http import FetchError, Http
from .planner import Planner
from .presets import PRESETS
from .providers.community import DEFAULT_BASE_URL
from .providers.fuel import OilBulletin
from .report import render_text, to_dict

DEFAULT_CACHE = Path("~/.cache/joulney")


async def _plan(args: argparse.Namespace) -> int:
    trip = load_trip_file(args.trip)
    if args.lang:
        trip.lang = args.lang
    cache = None if args.no_cache else (args.cache_dir or DEFAULT_CACHE)
    async with Http(cache_dir=cache) as http:
        planner = Planner(http, community_base_url="" if args.bundled_data else DEFAULT_BASE_URL)
        res = await planner.plan(trip)
    if args.json:
        print(json.dumps(to_dict(res), ensure_ascii=False, indent=2))
    else:
        print(render_text(res))
    return 0


async def _fuel_snapshot(out: Path) -> int:
    async with Http() as http:
        prices = await OilBulletin(http).prices()
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(prices.to_dict(), indent=1))
    print(f"fuel prices as of {prices.as_of} -> {out} ({len(prices.eur_per_litre)} countries)")
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="joulney", description="EV vs ICE trip cost & charging strategy planner")
    ap.add_argument("--version", action="version", version=f"joulney {__version__}")
    ap.add_argument("-v", "--verbose", action="store_true")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("plan", help="plan a trip from a TOML file")
    p.add_argument("trip", type=Path)
    p.add_argument("--json", action="store_true", help="machine-readable output")
    p.add_argument("--lang", choices=["pl", "en"])
    p.add_argument("--cache-dir", type=Path)
    p.add_argument("--no-cache", action="store_true")
    p.add_argument("--bundled-data", action="store_true", help="do not fetch community data from GitHub")
    sub.add_parser("presets", help="list vehicle presets")
    fs = sub.add_parser("fuel-snapshot", help="save EU Oil Bulletin prices as JSON (used by the web app)")
    fs.add_argument("out", type=Path)
    args = ap.parse_args(argv)
    logging.basicConfig(level=logging.DEBUG if args.verbose else logging.WARNING)
    if args.cmd == "presets":
        for key, v in PRESETS.items():
            extra = f"{v['battery_kwh']} kWh" if v["type"] == "ev" else f"{v['fuel']}, {v['tank_l']} l"
            print(f"{key:20s} {v['type']:4s} {v['name']} ({extra})")
        return 0
    if args.cmd == "fuel-snapshot":
        return asyncio.run(_fuel_snapshot(args.out))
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
