from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from email.utils import parsedate_to_datetime
from pathlib import Path
from typing import Iterable


@dataclass(frozen=True)
class StoredEmail:
    uid: int
    subject: str
    sender: str
    received_at: str
    raw_text: str


@dataclass(frozen=True)
class Listing:
    url: str
    domain: str
    title: str | None
    price: int | None
    mileage: int | None
    year: int | None
    email_received_at: str | None
    image_url: str | None
    exterior_color: str | None
    interior_color: str | None
    matched: bool
    notes: str | None


def connect(db_path: Path) -> sqlite3.Connection:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    return conn


def init_db(conn: sqlite3.Connection) -> None:
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS meta (
            key TEXT PRIMARY KEY,
            value TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS emails (
            uid INTEGER PRIMARY KEY,
            subject TEXT NOT NULL,
            sender TEXT NOT NULL,
            received_at TEXT NOT NULL,
            raw_text TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS listings (
            url TEXT PRIMARY KEY,
            domain TEXT NOT NULL,
            title TEXT,
            price INTEGER,
            mileage INTEGER,
            year INTEGER,
            email_received_at TEXT,
            image_url TEXT,
            exterior_color TEXT,
            interior_color TEXT,
            matched INTEGER NOT NULL,
            notes TEXT
        );
        """
    )
    columns = {
        row["name"] for row in conn.execute("PRAGMA table_info(listings)").fetchall()
    }
    if "email_received_at" not in columns:
        conn.execute("ALTER TABLE listings ADD COLUMN email_received_at TEXT")
    if "image_url" not in columns:
        conn.execute("ALTER TABLE listings ADD COLUMN image_url TEXT")
    conn.commit()


def get_last_uid(conn: sqlite3.Connection, mailbox_key: str) -> int:
    row = conn.execute("SELECT value FROM meta WHERE key = ?", (mailbox_key,)).fetchone()
    if row is None:
        return 0
    try:
        return int(row["value"])
    except ValueError:
        return 0


def set_last_uid(conn: sqlite3.Connection, mailbox_key: str, uid: int) -> None:
    conn.execute(
        "INSERT INTO meta (key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value",
        (mailbox_key, str(uid)),
    )
    conn.commit()


def save_emails(conn: sqlite3.Connection, emails: Iterable[StoredEmail]) -> int:
    rows = [
        (email.uid, email.subject, email.sender, email.received_at, email.raw_text)
        for email in emails
    ]
    if not rows:
        return 0
    conn.executemany(
        """
        INSERT OR IGNORE INTO emails (uid, subject, sender, received_at, raw_text)
        VALUES (?, ?, ?, ?, ?)
        """,
        rows,
    )
    conn.commit()
    return conn.total_changes


def save_listings(conn: sqlite3.Connection, listings: Iterable[Listing]) -> int:
    rows = [
        (
            listing.url,
            listing.domain,
            listing.title,
            listing.price,
            listing.mileage,
            listing.year,
            listing.email_received_at,
            listing.image_url,
            listing.exterior_color,
            listing.interior_color,
            1 if listing.matched else 0,
            listing.notes,
        )
        for listing in listings
    ]
    if not rows:
        return 0
    conn.executemany(
        """
        INSERT OR REPLACE INTO listings (
            url, domain, title, price, mileage, year, email_received_at, image_url, exterior_color, interior_color, matched, notes
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        rows,
    )
    conn.commit()
    return conn.total_changes


def get_recent_matches(conn: sqlite3.Connection, limit: int = 50) -> list[sqlite3.Row]:
    rows = conn.execute(
        """
        SELECT url, domain, title, price, mileage, year, email_received_at, image_url, exterior_color, interior_color, notes
        FROM listings
        WHERE matched = 1
        """,
    ).fetchall()

    def sort_key(row: sqlite3.Row) -> tuple[float, str]:
        value = row["email_received_at"]
        if not value:
            return (float("-inf"), row["url"])
        try:
            return (parsedate_to_datetime(value).timestamp(), row["url"])
        except (TypeError, ValueError, IndexError, OverflowError):
            return (float("-inf"), row["url"])

    return sorted(rows, key=sort_key, reverse=True)[:limit]
