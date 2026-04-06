from __future__ import annotations

import re
from dataclasses import dataclass
from html import unescape
from urllib.parse import parse_qs, unquote, urlparse, urlunparse


URL_RE = re.compile(r'https?://[^\s<>"]+')
PRICE_RE = re.compile(r"\$\s*([0-9][0-9,]{2,})")
MILES_RE = re.compile(r"([0-9][0-9,]{2,})\s*(miles|mi)\b", re.IGNORECASE)
MILES_K_RE = re.compile(r"([0-9]+(?:\.[0-9]+)?)\s*K\s*mi\b", re.IGNORECASE)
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
    if "carmax.com" in parsed.netloc.lower() and parsed.path.lower().startswith("/car/"):
        return urlunparse((parsed.scheme, parsed.netloc, parsed.path, "", "", ""))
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
    if match:
        return int(match.group(1).replace(",", ""))
    abbreviated_match = MILES_K_RE.search(text)
    if not abbreviated_match:
        return None
    return int(float(abbreviated_match.group(1)) * 1000)


def _parse_year(text: str) -> int | None:
    match = YEAR_RE.search(text)
    if not match:
        return None
    return int(match.group(1))


def _extract_carmax_details(raw_text: str, car_id: str, start: int, end: int) -> tuple[str | None, int | None, int | None, int | None, str | None, str | None]:
    image_marker = f"https://img2.carmax.com/image/{car_id}"
    image_position = raw_text.find(image_marker)
    if image_position >= 0:
        window_start = max(0, image_position - 200)
        window_end = min(len(raw_text), image_position + 7000)
    else:
        window_start = max(0, start - 1500)
        window_end = min(len(raw_text), end + 7000)
    context = raw_text[window_start:window_end]

    title_match = re.search(
        r'class="carinfo_mbl[^"]*"[^>]*>\s*(?P<title>.*?)</a>',
        context,
        re.IGNORECASE | re.DOTALL,
    )
    title = _clean_context(title_match.group("title")) if title_match else None

    image_match = re.search(
        rf'src=["\'](https://img2\.carmax\.com/image/{re.escape(car_id)}[^"\']*)["\']',
        context,
        re.IGNORECASE,
    )
    image_url = image_match.group(1).replace("&amp;", "&") if image_match else None

    content_text = _clean_context(context)
    year = _parse_year(title or content_text)
    return (
        title,
        _parse_price(content_text),
        _parse_miles(content_text),
        year,
        image_url,
        content_text,
    )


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
        price = _parse_price(context_text)
        mileage = _parse_miles(context_text)
        year = _parse_year(context_text)
        image_url = _extract_image_url(raw_text, match.start(), match.end())

        if "carmax.com" in domain:
            car_id_match = re.search(r"/car/(\d+)", urlparse(url).path)
            if car_id_match:
                (
                    carmax_title,
                    carmax_price,
                    carmax_mileage,
                    carmax_year,
                    carmax_image_url,
                    carmax_context,
                ) = _extract_carmax_details(raw_text, car_id_match.group(1), match.start(), match.end())
                title = carmax_title or title
                price = carmax_price
                mileage = carmax_mileage
                year = carmax_year
                image_url = carmax_image_url or image_url
                context_text = carmax_context or context_text

        listings.append(
            ParsedListing(
                url=url,
                domain=domain,
                title=title,
                price=price,
                mileage=mileage,
                year=year,
                image_url=image_url,
                exterior_color=None,
                interior_color=None,
                content_text=context_text or combined,
                notes=None,
            )
        )
    return listings
