"""Lever provider — public postings API (no auth).

Endpoint: https://api.lever.co/v0/postings/{slug}?mode=json
"""
from __future__ import annotations

from typing import List

from ..models import Job, clean_ws, now_iso
from .base import Provider, http_get
from ..observations import PartialBoard

API = "https://api.lever.co/v0/postings/{slug}?mode=json"


class LeverProvider(Provider):
    source = "lever"

    def fetch(self, run_id: str) -> List[Job]:
        data = http_get(API.format(slug=self.slug)).json()
        if not isinstance(data, list):
            raise ValueError("Lever returned an invalid posting list")
        company = self.slug.replace("-", " ").title()
        jobs: List[Job] = []
        seen_urls, seen_ids = set(), set()
        rejected = 0
        for p in data:
            if not isinstance(p, dict):
                rejected += 1
                continue
            title = clean_ws(p.get("text"))
            url = p.get("hostedUrl") or p.get("applyUrl") or ""
            ident = str(p.get("id") or "").strip()
            if (not title or not isinstance(url, str) or not url.strip()
                    or url in seen_urls or (ident and ident in seen_ids)):
                rejected += 1
                continue
            seen_urls.add(url)
            if ident:
                seen_ids.add(ident)
            loc = clean_ws((p.get("categories") or {}).get("location"))
            desc = clean_ws(p.get("descriptionPlain") or p.get("description"))
            jobs.append(Job(company=company, title=title, url=url, location=loc or None,
                            description=desc, description_raw=p.get("description") or "",
                            description_clean=desc, source=self.source, provider_slug=self.slug,
                            run_id=run_id, remote=("remote" in (loc or "").lower()) or None,
                            scraped_at=now_iso()))
        if rejected:
            raise PartialBoard(jobs, [], rejected)
        return jobs
