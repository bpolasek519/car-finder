from __future__ import annotations

import re
from dataclasses import dataclass
from html import unescape
from urllib.parse import urlparse


URL_RE = re.compile(r"https?://[^\s<>"]+")
PRICE_RE = re.compile(r"\$\s*([0-9][0-9,]{2,})")
MILES_RE = re.compile(r"([0-9][0-9,]{2,})\s*(miles|mi)\b", re.IGNORECASE)
YEAR_RE = re.compile(r"\b(20[0-2][0-9])\b")


@dataclass(frozen=True)
class ParsedListing:
    url: str
    domain: str
    title: str | None
    price: int | None
    mileage: int | None
    year: int | None
    exterior_color: str | None
    interior_color: str | None
    notes: str | None


def _strip_html(text: str) -> str:
    text = unescape(text)
    text = re.sub(r"<[^>]+>", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def _extract_urls(text: str) -> list[str]:
    return URL_RE.findall(text)


def _parse_price(text: str) -> int | None:
    match = PRICE_RE.search(text)
    if not match:
        return None
    return int(match.group(1).replace(",", ""))


def _parse_miles(text: str) -> int | None:
    match = MILES_RE.search(text)
    if not match:
        return None
    return int(match.group(1).replace(",", ""))


def _parse_year(text: str) -> int | None:
    match = YEAR_RE.search(text)
    if not match:
        return None
    return int(match.group(1))


def parse_email(subject: str, raw_text: str) -> list[ParsedListing]:
    text = _strip_html(raw_text)
    combined = f"{subject} {text}"
    urls = _extract_urls(combined)
    if not urls:
        return []

    price = _parse_price(combined)
    miles = _parse_miles(combined)
    year = _parse_year(combined)

    listings: list[ParsedListing] = []
    for url in urls:
        domain = urlparse(url).netloc.lower()
        listings.append(
            ParsedListing(
                url=url,
                domain=domain,
                title=subject or None,
                price=price,
                mileage=miles,
                year=year,
                exterior_color=None,
                interior_color=None,
                notes=None,
            )
        )
    return listings
