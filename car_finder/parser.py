from __future__ import annotations

import re
from dataclasses import dataclass
from html import unescape
from urllib.parse import parse_qs, unquote, urlparse


URL_RE = re.compile(r'https?://[^\s<>"]+')
PRICE_RE = re.compile(r"\$\s*([0-9][0-9,]{2,})")
MILES_RE = re.compile(r"([0-9][0-9,]{2,})\s*(miles|mi)\b", re.IGNORECASE)
YEAR_RE = re.compile(r"\b(20[0-2][0-9])\b")
TITLE_RE = re.compile(r"\b(20[0-2][0-9]\s+[A-Z][A-Za-z0-9&.-]*(?:\s+[A-Z0-9][A-Za-z0-9&.-]*){0,4})\b")
CONTEXT_CHARS_BEFORE_URL = 250
CONTEXT_CHARS_AFTER_URL = 1200
HTML_CONTEXT_CHARS_BEFORE_URL = 2500
HTML_CONTEXT_CHARS_AFTER_URL = 25000
IMG_SRC_RE = re.compile(r'<img[^>]+src=["\']([^"\']+)["\']', re.IGNORECASE)


@dataclass(frozen=True)
class ParsedListing:
    url: str
    domain: str
    title: str | None
    price: int | None
    mileage: int | None
    year: int | None
    image_url: str | None
    exterior_color: str | None
    interior_color: str | None
    content_text: str | None
    notes: str | None


def _strip_html(text: str) -> str:
    text = unescape(text)
    text = re.sub(r"<[^>]+>", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def _extract_urls(text: str) -> list[str]:
    return URL_RE.findall(text)


def _normalize_url(url: str) -> str:
    parsed = urlparse(url)
    query = parse_qs(parsed.query)
    for key in ("af_r", "url", "u", "target", "dest", "destination", "redirect", "redirect_url"):
        values = query.get(key)
        if not values:
            continue
        candidate = unquote(values[0]).strip()
        if candidate.startswith(("http://", "https://")):
            return candidate
    return url


def _is_listing_url(url: str) -> bool:
    parsed = urlparse(url)
    host = parsed.netloc.lower()
    path = parsed.path.lower()
    if not host:
        return False
    if "carfax.com" in host:
        return "/vehicle/" in path
    if "carmax.com" in host:
        return "/car/" in path
    if "carvana.com" in host:
        return "/vehicle/" in path or "/cars/" in path
    if "autotrader.com" in host:
        return "/cars-for-sale/vehicle/" in path or "/cars-for-sale/" in path
    return False


def _clean_context(text: str) -> str:
    cleaned = _strip_html(text)
    return re.sub(r"\s+", " ", cleaned).strip()


def _extract_image_url(raw_text: str, start: int, end: int) -> str | None:
    html_start = max(0, start - HTML_CONTEXT_CHARS_BEFORE_URL)
    html_end = min(len(raw_text), end + HTML_CONTEXT_CHARS_AFTER_URL)
    html_context = raw_text[html_start:html_end]
    candidates = IMG_SRC_RE.findall(html_context)
    if not candidates:
        return None

    for candidate in candidates:
        if "carfax-img.vast.com" in candidate or "vehicle" in candidate.lower():
            return candidate.replace("&amp;", "&")
    for candidate in candidates:
        lowered = candidate.lower()
        if any(token in lowered for token in (".jpg", ".jpeg", ".png", ".webp", "/640x480", "/320x")):
            return candidate.replace("&amp;", "&")
    return None


def _extract_title(text: str, fallback: str) -> str | None:
    match = TITLE_RE.search(text)
    if match:
        return match.group(1)
    return fallback or None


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
    listings: list[ParsedListing] = []
    seen_urls: set[str] = set()
    for match in URL_RE.finditer(raw_text):
        raw_url = match.group(0)
        url = _normalize_url(raw_url)
        if url in seen_urls or not _is_listing_url(url):
            continue
        seen_urls.add(url)
        start = max(0, match.start() - CONTEXT_CHARS_BEFORE_URL)
        end = min(len(raw_text), match.end() + CONTEXT_CHARS_AFTER_URL)
        context_text = _clean_context(raw_text[start:end])
        domain = urlparse(url).netloc.lower()
        title = _extract_title(context_text, subject)
        listings.append(
            ParsedListing(
                url=url,
                domain=domain,
                title=title,
                price=_parse_price(context_text),
                mileage=_parse_miles(context_text),
                year=_parse_year(context_text),
                image_url=_extract_image_url(raw_text, match.start(), match.end()),
                exterior_color=None,
                interior_color=None,
                content_text=context_text or combined,
                notes=None,
            )
        )
    return listings
