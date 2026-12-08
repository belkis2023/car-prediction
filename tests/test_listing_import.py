import unittest
from unittest.mock import patch

from listing_import import (
    ListingImportError,
    fetch_listing,
    listing_to_form_values,
    validate_listing_url,
)


class ListingImportTests(unittest.TestCase):
    def test_valid_listing_url_is_canonicalized_and_tracking_is_removed(self):
        canonical, brand, model = validate_listing_url(
            "https://automobile.tn/fr/occasion/peugeot/208/132611?utm_source=test"
        )
        self.assertEqual(
            canonical,
            "https://www.automobile.tn/fr/occasion/peugeot/208/132611",
        )
        self.assertEqual(brand, "peugeot")
        self.assertEqual(model, "208")

    def test_rejects_urls_outside_supported_host_and_listing_path(self):
        for url in (
            "http://www.automobile.tn/fr/occasion/peugeot/208/132611",
            "https://automobile.tn.example/fr/occasion/peugeot/208/132611",
            "https://example.com/fr/occasion/peugeot/208/132611",
            "https://automobile.tn/fr/occasion/",
            "https://user:pass@automobile.tn/fr/occasion/peugeot/208/132611",
            "https://automobile.tn:8443/fr/occasion/peugeot/208/132611",
            "https://[invalid/fr/occasion/peugeot/208/132611",
        ):
            with self.subTest(url=url), self.assertRaises(ListingImportError):
                validate_listing_url(url)

    def test_converts_scraper_fields_into_form_values(self):
        values, notes = listing_to_form_values(
            {
                "brand": "Peugeot",
                "model": "",
                "registration_date": "07.2013",
                "mileage_km": "58 000 km",
                "fuel": "Essence",
                "gearbox": "Manuelle",
                "power_cv": "5 cv",
                "body_type": "Citadine",
                "previous_owners": "1ère main",
                "seats": "5",
                "doors": "5",
                "engine_cc": "1 199 cm³",
                "transmission": "Traction",
                "power_hp": "82 ch dyn",
            },
            "peugeot",
            "208",
        )
        self.assertEqual(values["brand"], "peugeot")
        self.assertEqual(values["model_name"], "208")
        self.assertEqual(values["year"], 2013)
        self.assertEqual(values["mileage"], 58_000)
        self.assertTrue(values["has_mileage"])
        self.assertEqual(values["power_hp"], 82)
        self.assertEqual(values["engine_cc"], 1_199)
        self.assertEqual(values["power_cv"], 5)
        self.assertEqual(values["previous_owners"], 1)
        self.assertEqual(values["fuel_group"], "essence")
        self.assertEqual(values["gearbox"], "manuelle")
        self.assertEqual(values["body_type"], "citadine")
        self.assertEqual(values["transmission"], "traction")
        self.assertEqual(notes, [])

    def test_marks_unavailable_or_out_of_range_fields_for_review(self):
        values, notes = listing_to_form_values(
            {
                "brand": "",
                "model": "",
                "registration_date": "",
                "mileage_km": "900 000 km",
                "fuel": "GPL",
            },
            "mg",
            "hs",
        )
        self.assertEqual(values["brand"], "mg")
        self.assertEqual(values["model_name"], "hs")
        self.assertFalse(values["has_mileage"])
        self.assertNotIn("year", values)
        self.assertEqual(values["fuel_group"], "other")
        self.assertGreaterEqual(len(notes), 3)

    def test_rejects_missing_model_identity(self):
        with self.assertRaises(ListingImportError):
            listing_to_form_values({}, "", "")

    def test_fetch_is_not_called_for_an_untrusted_url(self):
        with patch("Data.raw.scraper.fetch") as fetch:
            with self.assertRaises(ListingImportError):
                fetch_listing("https://example.com/fr/occasion/a/b/123")
            fetch.assert_not_called()

    def test_existing_scraper_html_parser_feeds_form_values(self):
        html = """
        <html>
          <link rel="canonical" href="https://www.automobile.tn/fr/occasion/peugeot/208/123">
          <div><span>Marque</span><span>Peugeot</span></div>
          <div><span>Mise en circulation</span><span>07.2013</span></div>
          <div><span>Kilométrage</span><span>58 000 km</span></div>
          <div><span>Énergie</span><span>Essence</span></div>
          <div><span>Boîte vitesse</span><span>Manuelle</span></div>
          <div><span>Puissance fiscale</span><span>5 cv</span></div>
          <div><span>Carrosserie</span><span>Citadine</span></div>
          <div><span>Nombre de places</span><span>5</span></div>
          <div><span>Nombre de portes</span><span>5</span></div>
          <div><span>Cylindrée</span><span>1 199 cm³</span></div>
          <div><span>Transmission</span><span>Traction</span></div>
          <div><span>Puissance thermique</span><span>82 ch dyn</span></div>
        </html>
        """
        with patch("Data.raw.scraper.fetch", return_value=html) as fetch:
            values, notes, canonical = fetch_listing(
                "https://www.automobile.tn/fr/occasion/peugeot/208/123"
            )
        fetch.assert_called_once_with(
            canonical, allow_redirects=False
        )
        self.assertEqual(values["brand"], "peugeot")
        self.assertEqual(values["model_name"], "208")
        self.assertEqual(values["year"], 2013)
        self.assertEqual(values["mileage"], 58_000)
        self.assertEqual(values["power_hp"], 82)
        self.assertEqual(notes, [])


if __name__ == "__main__":
    unittest.main()
