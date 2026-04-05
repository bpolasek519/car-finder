from __future__ import annotations

from dataclasses import dataclass

from car_finder.config import FiltersConfig
from car_finder.parser import ParsedListing


@dataclass(frozen=True)
class FilterResult:
    matched: bool
    notes: str | None
    exterior_color: str | None
    interior_color: str | None


def _contains_model(text: str, models: tuple[str, ...]) -> bool:
    lowered = text.lower()
    return any(model.lower() in lowered for model in models)


def _find_color(text: str, colors: tuple[str, ...]) -> str | None:
    lowered = f" {text.lower()} "
    for color in colors:
        if f" {color.lower()} " in lowered:
            return color
    return None


def evaluate_listing(listing: ParsedListing, filters: FiltersConfig, content_text: str) -> FilterResult:
    notes: list[str] = []

    if not _contains_model(content_text, filters.models):
        notes.append("model_not_found")

    if listing.price is None:
        notes.append("price_missing")
    elif listing.price > filters.max_price:
        notes.append("price_over_max")

    if listing.mileage is None:
        notes.append("miles_missing")
    elif listing.mileage > filters.max_miles:
        notes.append("miles_over_max")

    if listing.year is None:
        notes.append("year_missing")
    elif listing.year < filters.min_year:
        notes.append("year_below_min")

    exterior_color = listing.exterior_color or _find_color(content_text, filters.exterior_colors)
    interior_color = listing.interior_color or _find_color(content_text, filters.interior_colors)

    if exterior_color is None:
        notes.append("exterior_color_missing")

    if interior_color is None:
        notes.append("interior_color_missing")

    matched = not notes
    return FilterResult(
        matched=matched,
        notes=",".join(notes) if notes else None,
        exterior_color=exterior_color,
        interior_color=interior_color,
    )
