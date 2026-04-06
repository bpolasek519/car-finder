from __future__ import annotations

import os
import re
from dataclasses import replace

from car_finder.parser import ParsedListing

try:
    from playwright.sync_api import TimeoutError as PlaywrightTimeoutError
    from playwright.sync_api import sync_playwright
except ImportError:  # pragma: no cover - exercised when dependency is absent at runtime.
    PlaywrightTimeoutError = TimeoutError
    sync_playwright = None


NAVIGATION_TIMEOUT_MS = 30_000
POST_LOAD_WAIT_MS = 1_500
CARFAX_DOMAIN = "carfax.com"


def _append_note(existing: str | None, note: str | None) -> str | None:
    if not note:
        return existing
    if not existing:
        return note
    parts = [part for part in existing.split(",") if part]
    if note not in parts:
        parts.append(note)
    return ",".join(parts)


def _normalize_page_text(text: str) -> str:
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(r"[^\S\n]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def _looks_like_label(value: str) -> bool:
    lowered = value.lower().strip(": -")
    return lowered in {
        "exterior color",
        "interior color",
        "seller comments",
        "vehicle info",
        "basic info",
        "features",
    }


def _clean_color_value(value: str) -> str | None:
    cleaned = re.sub(r"\s+", " ", value).strip(" :-")
    if not cleaned or len(cleaned) > 40 or _looks_like_label(cleaned):
        return None
    return cleaned


def _extract_labeled_value(text: str, label: str) -> str | None:
    lines = [line.strip() for line in _normalize_page_text(text).splitlines()]
    for index, line in enumerate(lines):
        same_line = re.search(rf"^{re.escape(label)}\s*[:\-]?\s*(.+)$", line, re.IGNORECASE)
        if same_line:
            candidate = _clean_color_value(same_line.group(1))
            if candidate:
                return candidate

        if re.fullmatch(rf"{re.escape(label)}\s*[:\-]?", line, re.IGNORECASE):
            for candidate_line in lines[index + 1 : index + 4]:
                candidate = _clean_color_value(candidate_line)
                if candidate:
                    return candidate
    return None


def enrich_listing_from_page_text(listing: ParsedListing, page_text: str) -> ParsedListing:
    normalized_text = _normalize_page_text(page_text)
    if not normalized_text:
        return listing

    combined_text = normalized_text
    if listing.content_text:
        combined_text = f"{listing.content_text}\n{normalized_text}"

    exterior_color = listing.exterior_color or _extract_labeled_value(normalized_text, "Exterior color")
    interior_color = listing.interior_color or _extract_labeled_value(normalized_text, "Interior color")

    return replace(
        listing,
        content_text=combined_text,
        exterior_color=exterior_color,
        interior_color=interior_color,
    )


class ListingEnricher:
    def __init__(self) -> None:
        self.warning: str | None = None
        self._playwright = None
        self._browser = None
        self._context = None

    def __enter__(self) -> ListingEnricher:
        if sync_playwright is None:
            self.warning = (
                "CARFAX page enrichment is disabled because Playwright is not installed. "
                "Install the dependency and run `playwright install chromium` to enable live page lookup."
            )
            return self

        try:
            self._playwright = sync_playwright().start()
            browser = self._playwright.chromium
            headless = os.environ.get("CARFINDER_HEADFUL", "").strip() != "1"
            self._browser = browser.launch(headless=headless)
            self._context = self._browser.new_context()
        except Exception as exc:  # pragma: no cover - environment-dependent runtime path.
            self.warning = (
                "CARFAX page enrichment is unavailable. "
                f"Browser automation could not start: {exc}"
            )
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        if self._context is not None:
            self._context.close()
        if self._browser is not None:
            self._browser.close()
        if self._playwright is not None:
            self._playwright.stop()

    def enrich(self, listing: ParsedListing) -> ParsedListing:
        if CARFAX_DOMAIN not in listing.domain:
            return listing

        if self._context is None:
            return replace(listing, notes=_append_note(listing.notes, "carfax_page_lookup_unavailable"))

        page = self._context.new_page()
        try:
            page.goto(listing.url, wait_until="domcontentloaded", timeout=NAVIGATION_TIMEOUT_MS)
            page.wait_for_timeout(POST_LOAD_WAIT_MS)
            page_text = page.locator("body").inner_text(timeout=NAVIGATION_TIMEOUT_MS)
        except PlaywrightTimeoutError:
            return replace(listing, notes=_append_note(listing.notes, "carfax_page_lookup_timeout"))
        except Exception:
            return replace(listing, notes=_append_note(listing.notes, "carfax_page_lookup_failed"))
        finally:
            page.close()

        return enrich_listing_from_page_text(listing, page_text)
