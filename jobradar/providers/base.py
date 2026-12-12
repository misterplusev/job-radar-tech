"""Provider base class + shared HTTP helper."""
from __future__ import annotations

import time
from typing import List

import requests

from ..models import Job

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/122 Safari/537.36")


def http_get(url: str, timeout: int = 30, retries: int = 2, **kw) -> requests.Response:
    from email.utils import parsedate_to_datetime
    headers = {"User-Agent": UA, **kw.pop("headers", {})}
    for attempt in range(retries + 1):
        try:
            r = requests.get(url, headers=headers, timeout=timeout, **kw)
            r.raise_for_status()
            return r
        except requests.RequestException as exc:
            response = exc.response
            if attempt >= retries or (response is not None and response.status_code not in
                                      (408, 429, 500, 502, 503, 504)):
                raise
            delay = 1.5 * (attempt + 1)
            hint = response.headers.get("Retry-After") if response is not None else None
            if hint:
                try:
                    seconds = int(hint) if hint.isdecimal() else parsedate_to_datetime(hint).timestamp() - time.time()
                except (ValueError, TypeError, OverflowError):
                    raise exc
                if seconds > 30:
                    raise
                delay = max(delay, seconds)
            time.sleep(delay)
    raise ValueError("Invalid retry count")


class Provider:
    source: str = "base"

    def __init__(self, slug: str):
        self.slug = slug

    @property
    def provider_slug(self) -> str:
        return self.slug

    def fetch(self, run_id: str) -> List[Job]:  # pragma: no cover - abstract
        raise NotImplementedError
