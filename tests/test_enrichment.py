import unittest

from car_finder.enrichment import enrich_listing_from_page_text
from car_finder.parser import ParsedListing


class EnrichmentTests(unittest.TestCase):
    def test_enrich_listing_extracts_carfax_colors_from_multiline_labels(self) -> None:
        listing = ParsedListing(
            url="https://carfax.com/vehicle/123",
            domain="carfax.com",
            title="2023 Toyota Highlander",
            price=36994,
            mileage=21181,
            year=2023,
            exterior_color=None,
            interior_color=None,
            content_text="Email snippet",
            notes=None,
        )

        page_text = """
        Basic info
        Exterior color
        White
        Interior color
        Beige
        """

        enriched = enrich_listing_from_page_text(listing, page_text)

        self.assertEqual(enriched.exterior_color, "White")
        self.assertEqual(enriched.interior_color, "Beige")
        self.assertIn("Email snippet", enriched.content_text or "")
        self.assertIn("Exterior color", enriched.content_text or "")

    def test_enrich_listing_extracts_carfax_colors_from_same_line_labels(self) -> None:
        listing = ParsedListing(
            url="https://carfax.com/vehicle/456",
            domain="carfax.com",
            title="2024 Lexus RX",
            price=None,
            mileage=None,
            year=2024,
            exterior_color=None,
            interior_color=None,
            content_text=None,
            notes=None,
        )

        page_text = "Exterior color: Black\nInterior color: Tan"

        enriched = enrich_listing_from_page_text(listing, page_text)

        self.assertEqual(enriched.exterior_color, "Black")
        self.assertEqual(enriched.interior_color, "Tan")
        self.assertEqual(enriched.content_text, "Exterior color: Black\nInterior color: Tan")


if __name__ == "__main__":
    unittest.main()
