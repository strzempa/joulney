"""Browser entry point (Pyodide). Uses the page's ``fetch`` and Cache API through tiny JS helpers.

The page must define ``globalThis.joulneyFetch(method, url, body, contentType)`` returning
``{status, bytes: Uint8Array}`` and ``globalThis.joulneyCache.get(key, ttlSeconds)`` / ``.put(key, bytes)``.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from typing import Any
from urllib.parse import urlencode

from .config import trip_from_dict
from .http import BaseHttp, FetchError, cache_key  # noqa: F401  (re-exported for the page)
from .planner import Planner
from .presets import PRESETS
from .report import render_text, to_dict


class BrowserHttp(BaseHttp):
    def __init__(self) -> None:
        super().__init__()
        import js  # type: ignore[import-not-found]

        self._js = js

    async def _send(self, method, url, params, data, json_body=None, timeout_s=None):  # type: ignore[override]
        if params:
            url = f"{url}{'&' if '?' in url else '?'}{urlencode(params)}"
        body, ctype = None, None
        if json_body is not None:
            # text/plain keeps it a "simple" CORS request (no preflight); the APIs parse the body anyway.
            body, ctype = json.dumps(json_body, separators=(",", ":")), "text/plain"
        elif data is not None:
            body, ctype = urlencode(data), "application/x-www-form-urlencoded"
        try:
            res = await self._js.joulneyFetch(method, url, body, ctype, int((timeout_s or 45) * 1000))
        except Exception as err:  # JS network errors surface as JsException
            raise FetchError(f"{url.split('/')[2]}: {err}") from err
        return int(res.status), bytes(res.bytes.to_py())

    async def _cache_get(self, key: str, ttl: float) -> bytes | None:
        try:
            res = await self._js.joulneyCache.get(key, ttl)
        except Exception:
            return None
        if res is None or not hasattr(res, "to_py"):  # JS null arrives as None or JsNull depending on Pyodide
            return None
        return bytes(res.to_py())

    async def _cache_put(self, key: str, body: bytes) -> None:
        try:
            from pyodide.ffi import to_js  # type: ignore[import-not-found]

            await self._js.joulneyCache.put(key, to_js(body))
        except Exception:
            pass


_last: Any = None  # the last plan, for exports on demand


def export_json(index: int, night: bool = False, plan_url: str | None = None) -> str:
    """Navigation links, schedule text, GPX and calendar for ``plans[index]`` of the last plan (or its night
    variant)."""
    from .export import exports, night_for

    res = _last
    if res is None:
        return json.dumps({"error": "no plan"})
    plan, opt = res.plans[index], None
    if night:
        nf = night_for(res, plan)
        if nf:
            plan, opt = nf
    return json.dumps(exports(res, plan, opt, plan_url), ensure_ascii=False)


def presets_json() -> str:
    return json.dumps(PRESETS)


async def plan_json(config: str, progress: Callable[[str], Any] | None = None,
                    fuel_snapshot_url: str | None = None, eipa_snapshot_url: str | None = None,
                    station_snapshot_url: str | None = None, tankerkoenig_key: str | None = None,
                    market_snapshot_url: str | None = None) -> str:
    """config: JSON with the same structure as a trip TOML file. Returns the report as JSON (+ text)."""
    trip = trip_from_dict(json.loads(config))
    planner = Planner(BrowserHttp(), progress=progress, fuel_snapshot_url=fuel_snapshot_url,
                      eipa_snapshot_url=eipa_snapshot_url, station_snapshot_url=station_snapshot_url,
                      tankerkoenig_key=tankerkoenig_key, market_snapshot_url=market_snapshot_url)
    res = await planner.plan(trip)
    global _last
    _last = res
    out = to_dict(res, geometry=True)
    out["text"] = render_text(res)
    return json.dumps(out, ensure_ascii=False)
