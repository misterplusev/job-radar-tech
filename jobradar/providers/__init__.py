"""Ingestion providers. One module per source; each returns List[Job] via the Job contract."""
from typing import List

from .base import Provider
from .greenhouse import GreenhouseProvider
from .lever import LeverProvider
from .ashby import AshbyProvider
from .amazon import AmazonProvider
from .workday import WorkdayProvider

_REGISTRY = {
    "greenhouse": GreenhouseProvider,
    "lever": LeverProvider,
    "ashby": AshbyProvider,
    "amazon": AmazonProvider,
    "workday": WorkdayProvider,
}


def build_providers(targets: dict) -> List[Provider]:
    """Instantiate providers from config/targets.json.

    Target entries are strings ("slug") or objects ({"slug": ..., "content": false}).
    """
    unknown = sorted(k for k in targets if not k.startswith("_") and k not in _REGISTRY)
    if unknown:
        raise ValueError(f"Unknown scheduled provider groups: {unknown}")
    seen = set()
    providers: List[Provider] = []
    for source, cls in _REGISTRY.items():
        if not isinstance(targets.get(source, []), list):
            raise ValueError(f"Expected list for {source}")
        for entry in targets.get(source, []):
            if isinstance(entry, dict):
                slug = entry.get("slug") or ""
                opts = {k: v for k, v in entry.items() if k != "slug"}
            else:
                slug = entry
                opts = {}
            if not isinstance(slug, str) or not slug.strip() or slug != slug.strip() or (source, slug.casefold()) in seen:
                raise ValueError(f"Missing or duplicate provider identity for {source}")
            seen.add((source, slug.casefold()))
            providers.append(cls(slug, **opts) if opts else cls(slug))
    return providers
