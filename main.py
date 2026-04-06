from __future__ import annotations

import argparse
from email.utils import parsedate_to_datetime
import html
import os
from pathlib import Path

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
from car_finder.parser import parse_email
from car_finder.storage import Listing, StoredEmail, connect, get_last_uid, get_recent_matches, init_db, save_emails, save_listings, set_last_uid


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


def _render_text_report(rows: list[object]) -> str:
    if not rows:
        return "No matched listings found."

    lines = [f"Car Finder Matches ({len(rows)})", ""]
    for index, row in enumerate(rows, start=1):
        title = row["title"] or "Untitled listing"
        lines.append(f"{index}. {title}")
        lines.append(f"   Year: {_format_year(row['year'])}")
        lines.append(f"   Price: {_format_price(row['price'])}")
        lines.append(f"   Miles: {_format_mileage(row['mileage'])}")
        lines.append(f"   Emailed: {_format_email_date(row['email_received_at'])}")
        lines.append(f"   Source: {row['domain']}")
        lines.append(f"   URL: {row['url']}")
        if row["notes"]:
            lines.append(f"   Notes: {row['notes']}")
        lines.append("")
    return "\n".join(lines).rstrip()


def _render_html_report(rows: list[object]) -> str:
    items: list[str] = []
    for row in rows:
        title = html.escape(row["title"] or "Untitled listing")
        domain = html.escape(row["domain"])
        url = html.escape(row["url"])
        notes = html.escape(row["notes"] or "No notes")
        emailed = html.escape(_format_email_date(row["email_received_at"]))
        image_url = row["image_url"]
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
                <p class="meta">{_format_year(row["year"])} · {_format_price(row["price"])} · {_format_mileage(row["mileage"])}</p>
                <p class="meta">Emailed: {emailed}</p>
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

    print("Matches:")
    for listing in matched:
        price = f"${listing.price}" if listing.price else "(price unknown)"
        miles = f"{listing.mileage} mi" if listing.mileage else "(miles unknown)"
        year = listing.year or "(year unknown)"
        print(f"- {year} {listing.title or ''} | {price} | {miles} | {listing.url}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Car finder email alert ingest")
    parser.add_argument("command", choices=["run", "report"], help="Command to run")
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


if __name__ == "__main__":
    main()
