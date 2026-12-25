"""Greenhouse provider — uses the public boards API (no auth).

Endpoint: https://boards-api.greenhouse.io/v1/boards/{slug}/jobs?content=true
Covers a large share of tech companies and startups that host careers on Greenhouse.
"""
from __future__ import annotations

import html
import re
from typing import List

from bs4 import BeautifulSoup

from ..models import Job, clean_ws, now_iso
from .base import Provider, http_get
from ..observations import PartialBoard

API = "https://boards-api.greenhouse.io/v1/boards/{slug}/jobs?content=true"


def _strip_html(raw: str) -> str:
    if not raw:
        return ""
    text = BeautifulSoup(html.unescape(raw), "html.parser").get_text("\n", strip=True)
    return re.sub(r"\n{3,}", "\n\n", text).strip()


class GreenhouseProvider(Provider):
    source = "greenhouse"

    def __init__(self, slug: str, content: bool = True):
        super().__init__(slug)
        self.content = content

    def fetch(self, run_id: str) -> List[Job]:
        url = API.format(slug=self.slug)
        if not self.content:
            url = url.replace("?content=true", "")
        data = http_get(url).json()
        if not isinstance(data, dict) or not isinstance(data.get("jobs"), list):
            raise ValueError("greenhouse returned an invalid posting list")
        # The board says how many postings it has. A list that does not match is not a complete reading,
        # and only a complete reading may close the jobs it does not list.
        meta = data.get("meta")
        total = meta.get("total") if isinstance(meta, dict) else None
        if total is not None and (type(total) is not int or total != len(data["jobs"])):
            raise ValueError(f"greenhouse reported {total} postings but listed {len(data['jobs'])}; "
                             "observation is incomplete")
        if not data["jobs"] and (type(total) is not int or total != 0):
            raise ValueError("Greenhouse empty without explicit zero")
        company = _board_company(data, self.slug)
        jobs: List[Job] = []
        seen_urls, seen_ids = set(), set()
        rejected = 0
        for j in data.get("jobs", []):
            if not isinstance(j, dict):
                rejected += 1
                continue
            title = clean_ws(j.get("title"))
            j_url = j.get("absolute_url") or ""
            ident = str(j.get("id") or "").strip()
            if (not title or not isinstance(j_url, str) or not j_url.strip()
                    or j_url in seen_urls or (ident and ident in seen_ids)):
                rejected += 1
                continue
            seen_urls.add(j_url)
            if ident:
                seen_ids.add(ident)
            location = clean_ws((j.get("location") or {}).get("name"))
            desc = _strip_html(j.get("content") or "")
            jobs.append(Job(
                company=company,
                title=title,
                url=j_url,
                location=location or None,
                description=desc,
                description_raw=j.get("content") or "",
                description_clean=desc,
                source=self.source,
                provider_slug=self.slug,
                run_id=run_id,
                remote=("remote" in (location or "").lower()) or None,
                # The date the employer first published the posting. The last-updated time moves on every
                # employer edit, which showed a wrong posted date and rewrote the stored row each time.
                posted_at=j.get("first_published") or j.get("updated_at"),
                scraped_at=now_iso(),
            ))
        if rejected:
            raise PartialBoard(jobs, [], rejected)
        return jobs


def _board_company(data: dict, slug: str) -> str:
    name = (data.get("name") or "").strip()
    if name:
        return name
    if slug in _BOARD_NAMES:
        return _BOARD_NAMES[slug]
    return slug.replace("-", " ").title()


_BOARD_NAMES = {
    "anthropic": "Anthropic",
    "databricks": "Databricks",
    "stripe": "Stripe",
    "coinbase": "Coinbase",
    "figma": "Figma",
    "airbnb": "Airbnb",
    "robinhood": "Robinhood",
    "waymo": "Waymo",
    "nuro": "Nuro",
    "flyzipline": "Zipline",
    "motional": "Motional",
    "kodiak": "Kodiak Robotics",
    "agilityrobotics": "Agility Robotics",
    "figure": "Figure",
    "apptronik": "Apptronik",
    "andurilindustries": "Anduril Industries",
    "locusrobotics": "Locus Robotics",
    "diligentrobotics": "Diligent Robotics",
}
