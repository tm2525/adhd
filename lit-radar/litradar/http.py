from __future__ import annotations

import json
import time
import urllib.error
import urllib.parse
import urllib.request

USER_AGENT = "lit-radar/0.1 (literature digest)"


class HttpError(RuntimeError):
    pass


class Client:
    """Tiny urllib wrapper: retries with backoff, and a minimum gap between calls per host."""

    def __init__(self, min_interval: dict[str, float] | None = None, retries: int = 4,
                 timeout: float = 60.0):
        self.min_interval = min_interval or {}
        self.retries = retries
        self.timeout = timeout
        self._last: dict[str, float] = {}

    def _throttle(self, host: str) -> None:
        gap = self.min_interval.get(host, 0.0)
        wait = self._last.get(host, 0.0) + gap - time.monotonic()
        if wait > 0:
            time.sleep(wait)
        self._last[host] = time.monotonic()

    def request(self, url: str, params: dict | None = None, data: dict | None = None) -> bytes:
        if params:
            url = f"{url}?{urllib.parse.urlencode(params, doseq=True)}"
        body = urllib.parse.urlencode(data, doseq=True).encode() if data is not None else None
        host = urllib.parse.urlparse(url).netloc
        delay = 1.0
        last_err: Exception | None = None
        for attempt in range(self.retries + 1):
            self._throttle(host)
            req = urllib.request.Request(url, data=body, headers={"User-Agent": USER_AGENT})
            try:
                with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                    return resp.read()
            except urllib.error.HTTPError as e:
                last_err = e
                if e.code not in (429, 500, 502, 503, 504):
                    raise HttpError(f"{e.code} from {host}: {e.reason}") from e
            except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
                last_err = e
            if attempt < self.retries:
                time.sleep(delay)
                delay *= 2
        raise HttpError(f"giving up on {host} after {self.retries + 1} tries: {last_err}")

    def get_json(self, url: str, params: dict | None = None) -> dict:
        return json.loads(self.request(url, params=params))
