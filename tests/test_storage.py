from pathlib import Path
import tempfile
import unittest

from car_finder.storage import Listing, connect, get_emailed_urls, get_unsent_matches, init_db, mark_listings_emailed, save_listings


class StorageTests(unittest.TestCase):
    def test_save_listings_preserves_email_sent_at_on_update(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            conn = connect(Path(tmpdir) / "car_finder.db")
            init_db(conn)

            save_listings(
                conn,
                [
                    Listing(
                        url="https://example.com/car-1",
                        domain="example.com",
                        title="2024 Example SUV",
                        price=35000,
                        mileage=12000,
                        year=2024,
                        email_received_at="Sun, 05 Apr 2026 09:00:00 -0500",
                        image_url=None,
                        exterior_color="black",
                        interior_color="tan",
                        matched=True,
                        notes=None,
                    )
                ],
            )

            mark_listings_emailed(
                conn,
                ["https://example.com/car-1"],
                "2026-04-05T09:30:00-05:00",
            )

            save_listings(
                conn,
                [
                    Listing(
                        url="https://example.com/car-1",
                        domain="example.com",
                        title="2024 Example SUV Premium",
                        price=34900,
                        mileage=11800,
                        year=2024,
                        email_received_at="Sun, 05 Apr 2026 18:00:00 -0500",
                        image_url="https://example.com/car-1.jpg",
                        exterior_color="black",
                        interior_color="tan",
                        matched=True,
                        notes="updated",
                    )
                ],
            )

            row = conn.execute(
                "SELECT title, price, email_sent_at FROM listings WHERE url = ?",
                ("https://example.com/car-1",),
            ).fetchone()

            self.assertEqual(row["title"], "2024 Example SUV Premium")
            self.assertEqual(row["price"], 34900)
            self.assertEqual(row["email_sent_at"], "2026-04-05T09:30:00-05:00")

    def test_get_emailed_urls_returns_only_sent_urls(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            conn = connect(Path(tmpdir) / "car_finder.db")
            init_db(conn)

            save_listings(
                conn,
                [
                    Listing(
                        url="https://example.com/sent",
                        domain="example.com",
                        title="Sent Car",
                        price=None,
                        mileage=None,
                        year=None,
                        email_received_at=None,
                        image_url=None,
                        exterior_color=None,
                        interior_color=None,
                        matched=True,
                        notes=None,
                    ),
                    Listing(
                        url="https://example.com/unsent",
                        domain="example.com",
                        title="Unsent Car",
                        price=None,
                        mileage=None,
                        year=None,
                        email_received_at=None,
                        image_url=None,
                        exterior_color=None,
                        interior_color=None,
                        matched=True,
                        notes=None,
                    ),
                ],
            )
            mark_listings_emailed(
                conn,
                ["https://example.com/sent"],
                "2026-04-05T09:30:00-05:00",
            )

            emailed = get_emailed_urls(
                conn,
                ["https://example.com/sent", "https://example.com/unsent"],
            )

            self.assertEqual(emailed, {"https://example.com/sent"})

    def test_get_unsent_matches_returns_only_matched_unsent_rows(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            conn = connect(Path(tmpdir) / "car_finder.db")
            init_db(conn)

            save_listings(
                conn,
                [
                    Listing(
                        url="https://example.com/sent",
                        domain="example.com",
                        title="Sent Car",
                        price=None,
                        mileage=None,
                        year=2024,
                        email_received_at="Sun, 05 Apr 2026 09:00:00 -0500",
                        image_url=None,
                        exterior_color=None,
                        interior_color=None,
                        matched=True,
                        notes=None,
                    ),
                    Listing(
                        url="https://example.com/unsent",
                        domain="example.com",
                        title="Unsent Car",
                        price=None,
                        mileage=None,
                        year=2025,
                        email_received_at="Sun, 05 Apr 2026 10:00:00 -0500",
                        image_url=None,
                        exterior_color=None,
                        interior_color=None,
                        matched=True,
                        notes=None,
                    ),
                    Listing(
                        url="https://example.com/unmatched",
                        domain="example.com",
                        title="Unmatched Car",
                        price=None,
                        mileage=None,
                        year=2025,
                        email_received_at="Sun, 05 Apr 2026 11:00:00 -0500",
                        image_url=None,
                        exterior_color=None,
                        interior_color=None,
                        matched=False,
                        notes=None,
                    ),
                ],
            )
            mark_listings_emailed(
                conn,
                ["https://example.com/sent"],
                "2026-04-05T09:30:00-05:00",
            )

            rows = get_unsent_matches(conn)

            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0]["url"], "https://example.com/unsent")


if __name__ == "__main__":
    unittest.main()
