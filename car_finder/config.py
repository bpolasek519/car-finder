from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import tomllib


@dataclass(frozen=True)
class ImapConfig:
    host: str
    port: int
    label: str


@dataclass(frozen=True)
class FiltersConfig:
    max_price: int
    min_year: int
    max_miles: int
    exterior_colors: tuple[str, ...]
    interior_colors: tuple[str, ...]
    models: tuple[str, ...]


@dataclass(frozen=True)
class SourcesConfig:
    allowed_domains: tuple[str, ...]


@dataclass(frozen=True)
class AppConfig:
    imap: ImapConfig
    filters: FiltersConfig
    sources: SourcesConfig


def load_config(path: Path) -> AppConfig:
    with path.open("rb") as handle:
        raw = tomllib.load(handle)

    imap_raw = raw.get("imap", {})
    filters_raw = raw.get("filters", {})
    sources_raw = raw.get("sources", {})

    imap = ImapConfig(
        host=str(imap_raw.get("host", "imap.gmail.com")),
        port=int(imap_raw.get("port", 993)),
        label=str(imap_raw.get("label", "car-alerts")),
    )

    filters = FiltersConfig(
        max_price=int(filters_raw.get("max_price", 40000)),
        min_year=int(filters_raw.get("min_year", 2023)),
        max_miles=int(filters_raw.get("max_miles", 40000)),
        exterior_colors=tuple(filters_raw.get("exterior_colors", [])),
        interior_colors=tuple(filters_raw.get("interior_colors", [])),
        models=tuple(filters_raw.get("models", [])),
    )

    sources = SourcesConfig(
        allowed_domains=tuple(sources_raw.get("allowed_domains", [])),
    )

    return AppConfig(imap=imap, filters=filters, sources=sources)
