from __future__ import annotations

import argparse
import os
from pathlib import Path

from car_finder.config import load_config
from car_finder.filters import evaluate_listing
from car_finder.imap_client import fetch_messages
from car_finder.parser import parse_email
from car_finder.storage import Listing, StoredEmail, connect, get_last_uid, init_db, save_emails, save_listings, set_last_uid


def _env_or_raise(key: str) -> str:
    value = os.environ.get(key)
    if not value:
        raise RuntimeError(f"Missing required environment variable: {key}")
    return value


def _domain_allowed(domain: str, allowed: tuple[str, ...]) -> bool:
    if not allowed:
        return True
    domain = domain.lower()
    return any(domain == item.lower() or domain.endswith(f".{item.lower()}") for item in allowed)


def run(args: argparse.Namespace) -> None:
    config = load_config(Path(args.config))
    username = _env_or_raise("CARFINDER_GMAIL_USER")
    password = _env_or_raise("CARFINDER_GMAIL_APP_PASSWORD")

    conn = connect(Path(args.db))
    init_db(conn)

    mailbox_key = f"imap:{config.imap.label}"
    last_uid = get_last_uid(conn, mailbox_key)

    messages = list(
        fetch_messages(
            host=config.imap.host,
            port=config.imap.port,
            username=username,
            password=password,
            label=config.imap.label,
            last_uid=last_uid,
        )
    )

    if not messages:
        print("No new emails.")
        return

    stored_emails = [
        StoredEmail(
            uid=msg.uid,
            subject=msg.subject,
            sender=msg.sender,
            received_at=msg.received_at,
            raw_text=msg.raw_text,
        )
        for msg in messages
    ]
    save_emails(conn, stored_emails)
    set_last_uid(conn, mailbox_key, max(msg.uid for msg in messages))

    listings: list[Listing] = []
    seen_urls: set[str] = set()
    for msg in messages:
        parsed = parse_email(msg.subject, msg.raw_text)
        for listing in parsed:
            if listing.url in seen_urls:
                continue
            seen_urls.add(listing.url)
            if not _domain_allowed(listing.domain, config.sources.allowed_domains):
                continue
            content_text = listing.content_text or f"{msg.subject} {msg.raw_text}"
            result = evaluate_listing(listing, config.filters, content_text)
            listings.append(
                Listing(
                    url=listing.url,
                    domain=listing.domain,
                    title=listing.title,
                    price=listing.price,
                    mileage=listing.mileage,
                    year=listing.year,
                    exterior_color=result.exterior_color,
                    interior_color=result.interior_color,
                    matched=result.matched,
                    notes=result.notes,
                )
            )

    if listings:
        save_listings(conn, listings)

    matched = [listing for listing in listings if listing.matched]
    if not matched:
        print(f"Stored {len(listings)} listings. No matches yet.")
        return

    print("Matches:")
    for listing in matched:
        price = f"${listing.price}" if listing.price else "(price unknown)"
        miles = f"{listing.mileage} mi" if listing.mileage else "(miles unknown)"
        year = listing.year or "(year unknown)"
        print(f"- {year} {listing.title or ''} | {price} | {miles} | {listing.url}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Car finder email alert ingest")
    parser.add_argument("command", choices=["run"], help="Command to run")
    parser.add_argument(
        "--config",
        default="config.toml",
        help="Path to config file (default: config.toml)",
    )
    parser.add_argument(
        "--db",
        default="data/car_finder.db",
        help="Path to SQLite database (default: data/car_finder.db)",
    )
    args = parser.parse_args()

    if args.command == "run":
        run(args)


if __name__ == "__main__":
    main()
