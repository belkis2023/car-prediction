import unittest
from pathlib import Path
from unittest.mock import patch

import streamlit as st
from streamlit.testing.v1 import AppTest

APP_PATH = Path(__file__).resolve().parents[1] / "streamlit_app.py"


class ListingPrefillAppTests(unittest.TestCase):
    def setUp(self):
        st.cache_data.clear()

    def test_imported_details_are_visible_editable_and_predictable(self):
        listing_url = (
            "https://www.automobile.tn/fr/occasion/peugeot/208/132611?app_test=prefill"
        )
        scraper_data = {
            "brand": "Peugeot",
            "model": "",
            "registration_date": "07.2013",
            "mileage_km": "58 000 km",
            "power_hp": "82 ch dyn",
            "engine_cc": "1 199 cm³",
            "power_cv": "5 cv",
            "fuel": "Essence",
            "gearbox": "Manuelle",
            "body_type": "Citadine",
            "transmission": "Traction",
            "previous_owners": "1ère main",
            "seats": "5",
            "doors": "5",
        }
        source_url = "https://www.automobile.tn/fr/occasion/peugeot/208/132611"

        with (
            patch("Data.raw.scraper.fetch", return_value="<html></html>") as fetch,
            patch(
                "Data.raw.scraper.parse_listing", return_value=scraper_data
            ),
        ):
            app = AppTest.from_file(str(APP_PATH), default_timeout=90).run()
            app.text_input(key="listing_url").set_value(listing_url).run()
            app.button(key="load_listing").click().run()

            self.assertFalse(app.exception, app.exception)
            fetch.assert_called_once_with(source_url, allow_redirects=False)
            self.assertEqual(app.text_input(key="brand").value, "peugeot")
            self.assertEqual(app.text_input(key="model_name").value, "208")
            self.assertEqual(app.number_input(key="year").value, 2013)
            self.assertEqual(app.number_input(key="mileage").value, 58_000)

            app.text_input(key="brand").set_value("peugeot updated")
            app.form_submit_button[0].click().run()
            self.assertEqual(app.text_input(key="brand").value, "peugeot updated")
            self.assertFalse(app.exception, app.exception)
            self.assertTrue(
                any("Estimated asking price:" in item.value for item in app.subheader)
            )

    def test_invalid_url_shows_error_without_fetching(self):
        with patch("Data.raw.scraper.fetch") as fetch:
            app = AppTest.from_file(str(APP_PATH), default_timeout=90).run()
            app.text_input(key="listing_url").set_value(
                "https://example.com/not-a-listing"
            ).run()
            app.button(key="load_listing").click().run()

            self.assertFalse(app.exception, app.exception)
            fetch.assert_not_called()
            self.assertTrue(
                any("Only HTTPS links from automobile.tn" in item.value for item in app.error)
            )


if __name__ == "__main__":
    unittest.main()
