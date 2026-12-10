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
from .report import render_text, to_dict

DEFAULT_CACHE = Path("~/.cache/joulney")


async def _plan(args: argparse.Namespace) -> int:
    trip = load_trip_file(args.trip)
    if args.lang:
        trip.lang = args.lang
    cache = None if args.no_cache else (args.cache_dir or DEFAULT_CACHE)
    async with Http(cache_dir=cache) as http:
        planner = Planner(http, community_base_url="" if args.bundled_data else DEFAULT_BASE_URL,
                          eipa_snapshot_url=args.eipa_snapshot or None)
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
    sub.add_parser("presets", help="list vehicle presets")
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
    if args.cmd == "fuel-snapshot":
        return asyncio.run(_fuel_snapshot(args.out))
    if args.cmd == "eipa-snapshot":
        return _eipa_snapshot(args.out, args.from_dir)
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
