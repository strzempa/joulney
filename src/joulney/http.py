"""HTTP client with on-disk cache, per-host politeness delays and retries.

All public data sources Joulney uses are free community/government services; be gentle with them.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any
from urllib.parse import urlencode, urlparse

import aiohttp

from . import __version__

_LOGGER = logging.getLogger(__name__)

DEFAULT_USER_AGENT = f"joulney/{__version__} (+https://github.com/strzempa/joulney)"

# Minimum seconds between requests to the same host (usage policies of public instances).
HOST_MIN_INTERVAL = {
    "nominatim.openstreetmap.org": 1.1,
    "valhalla1.openstreetmap.de": 1.0,
    "overpass-api.de": 1.0,
    "overpass.kumi.systems": 1.0,
}


class FetchError(RuntimeError):
    pass


def _is_json(body: bytes) -> bool:
    try:
        json.loads(body)
    except ValueError:
        return False
    return True


class Http:
    def __init__(
        self,
        session: aiohttp.ClientSession | None = None,
        cache_dir: Path | str | None = None,
        user_agent: str = DEFAULT_USER_AGENT,
        timeout_s: float = 60,
    ) -> None:
        self._own_session = session is None
        self._session = session
        self._cache_dir = Path(cache_dir).expanduser() if cache_dir else None
        self._ua = user_agent
        self._timeout = aiohttp.ClientTimeout(total=timeout_s)
        self._locks: dict[str, asyncio.Lock] = {}
        self._last: dict[str, float] = {}

    async def __aenter__(self) -> Http:
        return self

    async def __aexit__(self, *exc: object) -> None:
        await self.close()

    async def close(self) -> None:
        if self._own_session and self._session is not None:
            await self._session.close()
            self._session = None

    @property
    def session(self) -> aiohttp.ClientSession:
        if self._session is None:
            self._session = aiohttp.ClientSession()
        return self._session

    # ---------------------------------------------------------------- cache
    def _cache_path(self, key: str) -> Path | None:
        if not self._cache_dir:
            return None
        return self._cache_dir / hashlib.sha256(key.encode()).hexdigest()[:40]

    def _cache_read_sync(self, path: Path, ttl: float) -> bytes | None:
        try:
            if time.time() - path.stat().st_mtime > ttl:
                return None
            return path.read_bytes()
        except OSError:
            return None

    def _cache_write_sync(self, path: Path, data: bytes) -> None:
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            tmp = path.with_suffix(".tmp")
            tmp.write_bytes(data)
            tmp.replace(path)
        except OSError as err:
            _LOGGER.debug("cache write failed: %s", err)

    # ---------------------------------------------------------------- core
    async def _polite(self, host: str) -> asyncio.Lock:
        lock = self._locks.setdefault(host, asyncio.Lock())
        return lock

    async def request_bytes(
        self,
        method: str,
        url: str,
        *,
        params: dict[str, Any] | None = None,
        data: dict[str, Any] | None = None,
        ttl: float = 3600,
        retries: int = 2,
        validate: Callable[[bytes], bool] | None = None,
    ) -> bytes:
        key = f"{method} {url}?{urlencode(sorted((params or {}).items()))} {json.dumps(data, sort_keys=True)}"
        path = self._cache_path(key)
        if path and ttl > 0:
            cached = await asyncio.to_thread(self._cache_read_sync, path, ttl)
            if cached is not None:
                return cached

        host = urlparse(url).hostname or ""
        min_gap = HOST_MIN_INTERVAL.get(host, 0.0)
        lock = await self._polite(host)
        last_err: Exception | None = None
        for attempt in range(retries + 1):
            async with lock:
                wait = self._last.get(host, 0) + min_gap - time.monotonic()
                if wait > 0:
                    await asyncio.sleep(wait)
                try:
                    async with self.session.request(
                        method,
                        url,
                        params=params,
                        data=data,
                        headers={"User-Agent": self._ua, "Accept-Language": "en"},
                        timeout=self._timeout,
                    ) as resp:
                        body = await resp.read()
                        self._last[host] = time.monotonic()
                        if resp.status == 200 and validate is not None and not validate(body):
                            last_err = FetchError(f"{host}: invalid response body: {body[:200]!r}")
                        elif resp.status == 200:
                            if path and ttl > 0:
                                await asyncio.to_thread(self._cache_write_sync, path, body)
                            return body
                        else:
                            last_err = FetchError(f"{host}: HTTP {resp.status}: {body[:200]!r}")
                            if resp.status < 500 and resp.status != 429:
                                break
                except (aiohttp.ClientError, TimeoutError) as err:
                    self._last[host] = time.monotonic()
                    last_err = FetchError(f"{host}: {err!r}")
            await asyncio.sleep(1.5 * (attempt + 1))
        assert last_err is not None
        raise last_err

    async def get_json(self, url: str, params: dict[str, Any] | None = None, ttl: float = 3600) -> Any:
        return json.loads(await self.request_bytes("GET", url, params=params, ttl=ttl, validate=_is_json))

    async def post_json(self, url: str, data: dict[str, Any], ttl: float = 3600, retries: int = 2) -> Any:
        return json.loads(
            await self.request_bytes("POST", url, data=data, ttl=ttl, retries=retries, validate=_is_json)
        )

    async def get_bytes(self, url: str, params: dict[str, Any] | None = None, ttl: float = 3600) -> bytes:
        return await self.request_bytes("GET", url, params=params, ttl=ttl)
