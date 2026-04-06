from __future__ import annotations

import argparse
from datetime import datetime
from email.utils import parsedate_to_datetime
import html
import os
from pathlib import Path
from typing import Any

try:
    from dotenv import load_dotenv
except ModuleNotFoundError:  # pragma: no cover - optional until dependencies are installed
    def load_dotenv(*args: object, **kwargs: object) -> bool:
        dotenv_path = kwargs.get("dotenv_path")
        if not isinstance(dotenv_path, Path) or not dotenv_path.exists():
            return False

        loaded = False
        for line in dotenv_path.read_text(encoding="utf-8").splitlines():
            stripped = line.strip()
            if not stripped or stripped.startswith("#") or "=" not in stripped:
                continue
            key, value = stripped.split("=", 1)
            key = key.strip()
            value = value.strip().strip('"').strip("'")
            if key and key not in os.environ:
                os.environ[key] = value
                loaded = True
        return loaded

from car_finder.config import load_config
from car_finder.filters import evaluate_listing
from car_finder.imap_client import fetch_messages
from car_finder.mailer import send_email
from car_finder.parser import parse_email
from car_finder.storage import Listing, StoredEmail, connect, get_emailed_urls, get_last_uid, get_recent_matches, get_unsent_matches, init_db, mark_listings_emailed, save_emails, save_listings, set_last_uid


def _env_or_raise(key: str) -> str:
    value = os.environ.get(key)
    if not value:
        raise RuntimeError(f"Missing required environment variable: {key}")
    return value


def _load_repo_dotenv() -> None:
    dotenv_path = Path(__file__).resolve().with_name(".env")
    load_dotenv(dotenv_path=dotenv_path)


def _domain_allowed(domain: str, allowed: tuple[str, ...]) -> bool:
    if not allowed:
        return True
    domain = domain.lower()
    return any(domain == item.lower() or domain.endswith(f".{item.lower()}") for item in allowed)


def _format_price(price: int | None) -> str:
    return f"${price:,}" if price is not None else "Price unknown"


def _format_mileage(mileage: int | None) -> str:
    return f"{mileage:,} mi" if mileage is not None else "Miles unknown"


def _format_year(year: int | None) -> str:
    return str(year) if year is not None else "Year unknown"


def _format_colors(exterior_color: str | None, interior_color: str | None) -> str:
    parts: list[str] = []
    if exterior_color:
        parts.append(f"Exterior: {exterior_color}")
    if interior_color:
        parts.append(f"Interior: {interior_color}")
    return " | ".join(parts) if parts else "Colors unknown"


def _merge_notes(*note_groups: str | None) -> str | None:
    merged: list[str] = []
    for group in note_groups:
        if not group:
            continue
        for note in group.split(","):
            if note and note not in merged:
                merged.append(note)
    return ",".join(merged) if merged else None


def _format_email_date(value: str | None) -> str:
    if not value:
        return "Date unknown"
    try:
        return parsedate_to_datetime(value).strftime("%Y-%m-%d %H:%M %Z")
    except (TypeError, ValueError, IndexError):
        return value


def _row_value(row: Any, key: str) -> Any:
    if isinstance(row, dict):
        return row.get(key)
    try:
        return row[key]
    except (KeyError, TypeError, IndexError):
        return getattr(row, key)


def _rows_from_listings(listings: list[Listing]) -> list[dict[str, Any]]:
    return [
        {
            "url": listing.url,
            "domain": listing.domain,
            "title": listing.title,
            "price": listing.price,
            "mileage": listing.mileage,
            "year": listing.year,
            "email_received_at": listing.email_received_at,
            "image_url": listing.image_url,
            "exterior_color": listing.exterior_color,
            "interior_color": listing.interior_color,
            "notes": listing.notes,
        }
        for listing in listings
    ]


def _render_text_report(rows: list[object]) -> str:
    if not rows:
        return "No matched listings found."

    lines = [f"Car Finder Matches ({len(rows)})", ""]
    for index, row in enumerate(rows, start=1):
        title = _row_value(row, "title") or "Untitled listing"
        lines.append(f"{index}. {title}")
        lines.append(f"   Year: {_format_year(_row_value(row, 'year'))}")
        lines.append(f"   Price: {_format_price(_row_value(row, 'price'))}")
        lines.append(f"   Miles: {_format_mileage(_row_value(row, 'mileage'))}")
        lines.append(f"   Alert received: {_format_email_date(_row_value(row, 'email_received_at'))}")
        lines.append(f"   Source: {_row_value(row, 'domain')}")
        lines.append(f"   URL: {_row_value(row, 'url')}")
        if _row_value(row, "notes"):
            lines.append(f"   Notes: {_row_value(row, 'notes')}")
        lines.append("")
    return "\n".join(lines).rstrip()


def _render_html_report(rows: list[object]) -> str:
    items: list[str] = []
    for row in rows:
        title = html.escape(_row_value(row, "title") or "Untitled listing")
        domain = html.escape(_row_value(row, "domain"))
        url = html.escape(_row_value(row, "url"))
        notes = html.escape(_row_value(row, "notes") or "No notes")
        emailed = html.escape(_format_email_date(_row_value(row, "email_received_at")))
        image_url = _row_value(row, "image_url")
        image_markup = (
            f'<img class="thumb" src="{html.escape(image_url)}" alt="{title}">'
            if image_url
            else '<div class="thumb thumb-empty">No image</div>'
        )
        items.append(
            f"""
            <article class="card">
              <div class="card-copy">
                <div class="eyebrow">{domain}</div>
                <h2>{title}</h2>
                <p class="meta">{_format_year(_row_value(row, "year"))} · {_format_price(_row_value(row, "price"))} · {_format_mileage(_row_value(row, "mileage"))}</p>
                <p class="meta">Alert received: {emailed}</p>
                <p class="notes">{notes}</p>
                <a href="{url}">{url}</a>
              </div>
              <div class="card-media">
                {image_markup}
              </div>
            </article>
            """
        )

    cards = "\n".join(items) if items else '<p class="empty">No matched listings found.</p>'
    return f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Car Finder Preview</title>
  <style>
    :root {{
      color-scheme: light;
      --bg: #f4efe8;
      --ink: #1f2933;
      --muted: #52606d;
      --card: #fffdf8;
      --line: #d9cbb8;
      --accent: #9f3a2b;
    }}
    body {{
      margin: 0;
      background: linear-gradient(180deg, #efe6d7 0%, var(--bg) 100%);
      color: var(--ink);
      font-family: Georgia, "Times New Roman", serif;
    }}
    main {{
      max-width: 820px;
      margin: 0 auto;
      padding: 40px 20px 56px;
    }}
    h1 {{
      margin: 0 0 8px;
      font-size: 2.2rem;
    }}
    .subtitle {{
      margin: 0 0 28px;
      color: var(--muted);
      font-size: 1rem;
    }}
    .grid {{
      display: grid;
      gap: 16px;
    }}
    .card {{
      display: grid;
      grid-template-columns: minmax(0, 1fr) 220px;
      align-items: start;
      gap: 18px;
      background: var(--card);
      border: 1px solid var(--line);
      border-radius: 16px;
      padding: 18px 18px 16px;
      box-shadow: 0 10px 30px rgba(31, 41, 51, 0.06);
    }}
    .card-copy {{
      min-width: 0;
    }}
    .card-media {{
      display: flex;
      justify-content: flex-end;
    }}
    .thumb {{
      display: block;
      width: 100%;
      max-width: 220px;
      aspect-ratio: 4 / 3;
      object-fit: cover;
      border-radius: 14px;
      border: 1px solid var(--line);
      background: #efe6d7;
    }}
    .thumb-empty {{
      display: grid;
      place-items: center;
      color: var(--muted);
      font-size: 0.9rem;
    }}
    .eyebrow {{
      color: var(--accent);
      font-size: 0.78rem;
      font-weight: 700;
      letter-spacing: 0.08em;
      text-transform: uppercase;
    }}
    h2 {{
      margin: 8px 0 8px;
      font-size: 1.3rem;
    }}
    .meta, .notes {{
      margin: 0 0 10px;
      color: var(--muted);
    }}
    a {{
      color: var(--accent);
      word-break: break-all;
    }}
    .empty {{
      background: var(--card);
      border: 1px dashed var(--line);
      border-radius: 16px;
      padding: 24px;
    }}
    @media (max-width: 720px) {{
      .card {{
        grid-template-columns: 1fr;
      }}
      .card-media {{
        justify-content: flex-start;
      }}
      .thumb {{
        max-width: 100%;
      }}
    }}
  </style>
</head>
<body>
  <main>
    <h1>Car Finder Matches</h1>
    <p class="subtitle">{len(rows)} matched listings from the current database.</p>
    <section class="grid">
      {cards}
    </section>
  </main>
</body>
</html>
"""


def _build_email_subject(subject_prefix: str, count: int) -> str:
    today = datetime.now().strftime("%Y-%m-%d")
    noun = "match" if count == 1 else "matches"
    return f"{subject_prefix}: {count} new car {noun} for {today}"


def _format_recipients(recipients: tuple[str, ...]) -> str:
    return ", ".join(recipients)


def _send_match_email(config: Any, rows: list[object], *, subject_label: str) -> bool:
    if not config.email.enabled:
        return False
    if not config.email.recipients:
        raise RuntimeError("Email sending is enabled but [email].recipients is empty in config.toml")

    smtp_username = os.environ.get("CARFINDER_SMTP_USER") or os.environ.get("CARFINDER_GMAIL_USER")
    smtp_password = os.environ.get("CARFINDER_SMTP_PASSWORD") or os.environ.get("CARFINDER_GMAIL_APP_PASSWORD")
    if not smtp_username:
        raise RuntimeError("Missing required environment variable: CARFINDER_SMTP_USER")
    if not smtp_password:
        raise RuntimeError("Missing required environment variable: CARFINDER_SMTP_PASSWORD")

    text_body = _render_text_report(rows)
    html_body = _render_html_report(rows)
    subject = f"{config.email.subject_prefix}: {subject_label} ({len(rows)})"

    send_email(
        smtp_host=config.email.smtp_host,
        smtp_port=config.email.smtp_port,
        username=smtp_username,
        password=smtp_password,
        to_addresses=config.email.recipients,
        subject=subject,
        text_body=text_body,
        html_body=html_body,
        from_address=config.email.from_address or smtp_username,
    )
    return True


def _send_new_match_email(config: Any, matches: list[Listing]) -> bool:
    if not config.email.enabled:
        return False
    if not config.email.recipients:
        raise RuntimeError("Email sending is enabled but [email].recipients is empty in config.toml")

    smtp_username = os.environ.get("CARFINDER_SMTP_USER") or os.environ.get("CARFINDER_GMAIL_USER")
    smtp_password = os.environ.get("CARFINDER_SMTP_PASSWORD") or os.environ.get("CARFINDER_GMAIL_APP_PASSWORD")
    if not smtp_username:
        raise RuntimeError("Missing required environment variable: CARFINDER_SMTP_USER")
    if not smtp_password:
        raise RuntimeError("Missing required environment variable: CARFINDER_SMTP_PASSWORD")

    rows = _rows_from_listings(matches)
    text_body = _render_text_report(rows)
    html_body = _render_html_report(rows)
    subject = _build_email_subject(config.email.subject_prefix, len(matches))

    send_email(
        smtp_host=config.email.smtp_host,
        smtp_port=config.email.smtp_port,
        username=smtp_username,
        password=smtp_password,
        to_addresses=config.email.recipients,
        subject=subject,
        text_body=text_body,
        html_body=html_body,
        from_address=config.email.from_address or smtp_username,
    )
    return True


def backfill_email(args: argparse.Namespace) -> None:
    _load_repo_dotenv()
    config = load_config(Path(args.config))

    conn = connect(Path(args.db))
    init_db(conn)

    rows = list(get_unsent_matches(conn, limit=args.limit if args.limit > 0 else None))
    if not rows:
        print("No matched unsent listings found in the database.")
        return

    sent = _send_match_email(config, rows, subject_label="backfill of unsent car matches")
    if sent:
        sent_at = datetime.now().astimezone().isoformat(timespec="seconds")
        mark_listings_emailed(conn, (row["url"] for row in rows), sent_at)
        print(f"Emailed {len(rows)} backlog match(es) to {_format_recipients(config.email.recipients)}.")


def report(args: argparse.Namespace) -> None:
    conn = connect(Path(args.db))
    init_db(conn)
    rows = list(get_recent_matches(conn, limit=args.limit))
    text_report = _render_text_report(rows)
    print(text_report)

    if args.html_out:
        output_path = Path(args.html_out)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(_render_html_report(rows), encoding="utf-8")
        print(f"\nHTML preview written to {output_path}")


def run(args: argparse.Namespace) -> None:
    _load_repo_dotenv()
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
            notes = _merge_notes(result.notes, listing.notes)
            listings.append(
                Listing(
                    url=listing.url,
                    domain=listing.domain,
                    title=listing.title,
                    price=listing.price,
                    mileage=listing.mileage,
                    year=listing.year,
                    email_received_at=msg.received_at,
                    image_url=listing.image_url,
                    exterior_color=result.exterior_color,
                    interior_color=result.interior_color,
                    matched=result.matched,
                    notes=notes,
                )
            )

    if listings:
        save_listings(conn, listings)

    matched = [listing for listing in listings if listing.matched]
    if not matched:
        print(f"Stored {len(listings)} listings. No matches yet.")
        return

    previously_emailed_urls = get_emailed_urls(conn, (listing.url for listing in matched))
    new_matches = [listing for listing in matched if listing.url not in previously_emailed_urls]

    if new_matches:
        sent = _send_new_match_email(config, new_matches)
        if sent:
            sent_at = datetime.now().astimezone().isoformat(timespec="seconds")
            mark_listings_emailed(conn, (listing.url for listing in new_matches), sent_at)
            print(f"Emailed {len(new_matches)} new match(es) to {_format_recipients(config.email.recipients)}.")
    elif config.email.enabled:
        print("No newly found matches to email.")

    if new_matches:
        print("New matches:")
        for listing in new_matches:
            price = f"${listing.price}" if listing.price else "(price unknown)"
            miles = f"{listing.mileage} mi" if listing.mileage else "(miles unknown)"
            year = listing.year or "(year unknown)"
            print(f"- {year} {listing.title or ''} | {price} | {miles} | {listing.url}")
    else:
        print(f"Stored {len(listings)} listings. No new matches to send.")


def main() -> None:
    parser = argparse.ArgumentParser(description="Car finder email alert ingest")
    parser.add_argument("command", choices=["run", "report", "backfill-email"], help="Command to run")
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
    parser.add_argument(
        "--limit",
        type=int,
        default=20,
        help="Number of matched listings to include in report output (default: 20)",
    )
    parser.add_argument(
        "--html-out",
        default="",
        help="Optional path to write an HTML preview report",
    )
    args = parser.parse_args()

    if args.command == "run":
        run(args)
    elif args.command == "report":
        report(args)
    elif args.command == "backfill-email":
        backfill_email(args)


if __name__ == "__main__":
    main()
