import unittest

from car_finder.parser import parse_email


class ParseEmailTests(unittest.TestCase):
    def test_carmax_listing_is_deduped_and_enriched_from_card_html(self) -> None:
        subject = "We *just* found a car that matches your 2023-2025 Black and search."
        raw_text = """
        <html>
          <body>
            <!--
              <a href="https://www.carmax.com/car/28046103?adcode=ssnoacc&utm_campaign=ssnoaccinstant1&utm_source=abc&utm_medium=email&utm_content=cartile" target="_blank" role="button">
                View details
              </a>
            -->
            <a href="https://click.email-carmax.com/example">
              <img alt="vehicle image" src="https://img2.carmax.com/image/28046103" />
            </a>
            <td class="carinfo_mbl kmx_txt_interactive kmx_bg_brand">
              <a href="https://click.email-carmax.com/example" class="carinfo_mbl kmx_txt_interactive kmx_bg_brand">
                2025 Toyota
                <span class="noDesk"><br></span>
                Grand Highlander LE
              </a>
            </td>
            <td>
              $39,998<sup>*</sup>
            </td>
            <td>
              27K mi
            </td>
            <td>
              Available as of 3/23/2026 at CarMax McKinney, TX
            </td>
            <a href="https://www.carmax.com/car/28046103?adcode=ssnoacc&utm_campaign=ssnoaccinstant1&utm_source=abc&utm_medium=email&utm_content=explorefeatures&page=root">
              Explore the features
            </a>
          </body>
        </html>
        """

        listings = parse_email(subject, raw_text)

        self.assertEqual(len(listings), 1)
        self.assertEqual(listings[0].url, "https://www.carmax.com/car/28046103")
        self.assertEqual(listings[0].title, "2025 Toyota Grand Highlander LE")
        self.assertEqual(listings[0].price, 39998)
        self.assertEqual(listings[0].mileage, 27000)
        self.assertEqual(listings[0].year, 2025)
        self.assertEqual(listings[0].image_url, "https://img2.carmax.com/image/28046103")

    def test_carfax_listing_parses_mileage_beyond_short_url_window(self) -> None:
        subject = "Highlander just added near you"
        raw_text = """
        CARFAX Newly Listed Highlander $36,994 just added near you

        Check out these new listings near you!

        2023 Toyota Highlander
        <https://carfax-app.onelink.me/3ysv/?pid=email&af_r=https%3A%2F%2Fcarfax.com%2Fvehicle%2F5TDKDRAH3PS009577#lead-form>
        <https://carfax-app.onelink.me/3ysv/?pid=email&af_r=https%3A%2F%2Fcarfax.com%2Fvehicle%2F5TDKDRAH3PS009577#lead-form>
        $36,994
        FAIR VALUE
        <https://carfax-app.onelink.me/3ysv/?pid=email&af_r=https%3A%2F%2Fcarfax.com%2Fvehicle%2F5TDKDRAH3PS009577#lead-form>
        21,181 miles

        Search by Price
        """

        listings = parse_email(subject, raw_text)

        self.assertEqual(len(listings), 1)
        self.assertEqual(listings[0].url, "https://carfax.com/vehicle/5TDKDRAH3PS009577")
        self.assertEqual(listings[0].title, "2023 Toyota Highlander")
        self.assertEqual(listings[0].price, 36994)
        self.assertEqual(listings[0].mileage, 21181)
        self.assertEqual(listings[0].year, 2023)
        self.assertIsNone(listings[0].image_url)

    def test_carfax_listing_parses_image_url_from_html(self) -> None:
        subject = "Highlander just added near you"
        raw_text = """
        2024 Toyota Highlander
        <https://carfax-app.onelink.me/3ysv/?pid=email&af_r=https%3A%2F%2Fcarfax.com%2Fvehicle%2F5TDKDRBH4RS543043#lead-form>
        $37,764
        23,305 miles
        <!DOCTYPE html>
        <html>
          <body>
            <a href="https://link.carfax.com/a/click?vehicle=5TDKDRBH4RS543043">
              <img src="https://carfax-img.vast.com/carfax/v2/7901806178298549955/1/640x480" alt="2024" />
            </a>
          </body>
        </html>
        """

        listings = parse_email(subject, raw_text)

        self.assertEqual(len(listings), 1)
        self.assertEqual(listings[0].image_url, "https://carfax-img.vast.com/carfax/v2/7901806178298549955/1/640x480")


if __name__ == "__main__":
    unittest.main()
