"""HTTP layer with caching, per-host politeness delays and retries.

``BaseHttp`` holds the transport-independent logic; ``Http`` uses aiohttp + an on-disk cache (CLI, Home
Assistant) and ``joulney.web.BrowserHttp`` uses the browser's ``fetch`` + Cache API (PWA, via Pyodide).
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
from typing import TYPE_CHECKING, Any
from urllib.parse import urlencode, urlparse

from . import __version__

if TYPE_CHECKING:
    import aiohttp

_LOGGER = logging.getLogger(__name__)

DEFAULT_USER_AGENT = f"joulney/{__version__} (+https://github.com/strzempa/joulney)"

# Minimum seconds between requests to the same host (usage policies of public instances).
HOST_MIN_INTERVAL = {
    "nominatim.openstreetmap.org": 1.1,
    "valhalla1.openstreetmap.de": 1.0,
    "overpass-api.de": 1.0,
    "overpass.kumi.systems": 1.0,
    "overpass.private.coffee": 1.0,
}


class FetchError(RuntimeError):
    pass


def _is_json(body: bytes) -> bool:
    try:
        json.loads(body)
    except ValueError:
        return False
    return True


def cache_key(method: str, url: str, params: dict[str, Any] | None, data: Any) -> str:
    raw = f"{method} {url}?{urlencode(sorted((params or {}).items()))} {json.dumps(data, sort_keys=True)}"
    return hashlib.sha256(raw.encode()).hexdigest()[:40]


class BaseHttp:
    """Retries, rate limiting and cache orchestration; subclasses provide ``_send`` and the cache store."""

    def __init__(self) -> None:
        self._locks: dict[str, asyncio.Lock] = {}
        self._last: dict[str, float] = {}

    async def __aenter__(self) -> BaseHttp:
        return self

    async def __aexit__(self, *exc: object) -> None:
        await self.close()

    async def close(self) -> None:
        return None

    async def _send(
        self,
        method: str,
        url: str,
        params: dict[str, Any] | None,
        data: dict[str, Any] | None,
        json_body: Any = None,
        timeout_s: float | None = None,
    ) -> tuple[int, bytes]:
        """data = form fields; json_body = JSON document sent as the request body."""
        raise NotImplementedError

    async def _cache_get(self, key: str, ttl: float) -> bytes | None:
        return None

    async def _cache_put(self, key: str, body: bytes) -> None:
        return None

    async def request_bytes(
        self,
        method: str,
        url: str,
        *,
        params: dict[str, Any] | None = None,
        data: dict[str, Any] | None = None,
        json_body: Any = None,
        ttl: float = 3600,
        retries: int = 2,
        validate: Callable[[bytes], bool] | None = None,
        timeout_s: float | None = None,
    ) -> bytes:
        key = cache_key(method, url, params, data if json_body is None else json_body)
        if ttl > 0:
            cached = await self._cache_get(key, ttl)
            if cached is not None:
                return cached

        host = urlparse(url).hostname or ""
        min_gap = HOST_MIN_INTERVAL.get(host, 0.0)
        lock = self._locks.setdefault(host, asyncio.Lock())
        last_err: Exception | None = None
        for attempt in range(retries + 1):
            async with lock:
                wait = self._last.get(host, 0) + min_gap - time.monotonic()
                if wait > 0:
                    await asyncio.sleep(wait)
                try:
                    status, body = await self._send(method, url, params, data, json_body, timeout_s)
                except FetchError as err:
                    last_err = err
                    status, body = -1, b""
                self._last[host] = time.monotonic()
            if status == 200 and validate is not None and not validate(body):
                last_err = FetchError(f"{host}: invalid response body: {body[:200]!r}")
            elif status == 200:
                if ttl > 0:
                    await self._cache_put(key, body)
                return body
            elif status > 0:
                last_err = FetchError(f"{host}: HTTP {status}: {body[:200]!r}")
                if status < 500 and status != 429:
                    break
            if attempt < retries:
                await asyncio.sleep(1.5 * (attempt + 1))
        assert last_err is not None
        raise last_err

    async def get_json(self, url: str, params: dict[str, Any] | None = None, ttl: float = 3600) -> Any:
        return json.loads(await self.request_bytes("GET", url, params=params, ttl=ttl, validate=_is_json))

    async def post_json(
        self, url: str, data: dict[str, Any] | None = None, ttl: float = 3600, retries: int = 2,
        json_body: Any = None, timeout_s: float | None = None,
    ) -> Any:
        return json.loads(
            await self.request_bytes(
                "POST", url, data=data, json_body=json_body, ttl=ttl, retries=retries, validate=_is_json,
                timeout_s=timeout_s,
            )
        )

    async def get_bytes(self, url: str, params: dict[str, Any] | None = None, ttl: float = 3600) -> bytes:
        return await self.request_bytes("GET", url, params=params, ttl=ttl)


class Http(BaseHttp):
    """aiohttp transport with an on-disk cache."""

    def __init__(
        self,
        session: aiohttp.ClientSession | None = None,
        cache_dir: Path | str | None = None,
        user_agent: str = DEFAULT_USER_AGENT,
        timeout_s: float = 60,
    ) -> None:
        super().__init__()
        self._own_session = session is None
        self._session = session
        self._cache_dir = Path(cache_dir).expanduser() if cache_dir else None
        self._ua = user_agent
        self._timeout_s = timeout_s

    async def close(self) -> None:
        if self._own_session and self._session is not None:
            await self._session.close()
            self._session = None

    @property
    def session(self) -> aiohttp.ClientSession:
        import aiohttp

        if self._session is None:
            self._session = aiohttp.ClientSession()
        return self._session

    async def _send(
        self,
        method: str,
        url: str,
        params: dict[str, Any] | None,
        data: dict[str, Any] | None,
        json_body: Any = None,
        timeout_s: float | None = None,
    ) -> tuple[int, bytes]:
        import aiohttp

        host = urlparse(url).hostname or ""
        try:
            async with self.session.request(
                method,
                url,
                params=params,
                data=data if json_body is None else json.dumps(json_body),
                headers={"User-Agent": self._ua, "Accept-Language": "en"},
                timeout=aiohttp.ClientTimeout(total=timeout_s or self._timeout_s),
            ) as resp:
                return resp.status, await resp.read()
        except (aiohttp.ClientError, TimeoutError) as err:
            raise FetchError(f"{host}: {err!r}") from err

    # ---------------------------------------------------------------- disk cache
    def _path(self, key: str) -> Path | None:
        return self._cache_dir / key if self._cache_dir else None

    def _read_sync(self, path: Path, ttl: float) -> bytes | None:
        try:
            if time.time() - path.stat().st_mtime > ttl:
                return None
            return path.read_bytes()
        except OSError:
            return None

    def _write_sync(self, path: Path, data: bytes) -> None:
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            tmp = path.with_suffix(".tmp")
            tmp.write_bytes(data)
            tmp.replace(path)
        except OSError as err:
            _LOGGER.debug("cache write failed: %s", err)

    async def _cache_get(self, key: str, ttl: float) -> bytes | None:
        path = self._path(key)
        return await asyncio.to_thread(self._read_sync, path, ttl) if path else None

    async def _cache_put(self, key: str, body: bytes) -> None:
        path = self._path(key)
        if path:
            await asyncio.to_thread(self._write_sync, path, body)
