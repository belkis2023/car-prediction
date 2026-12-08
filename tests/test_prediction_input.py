import unittest

import numpy as np

from car_price_lib import (
    NEEDED_INPUT_COLUMNS,
    REFERENCE_YEAR,
    build_prediction_input,
)


class PredictionInputTests(unittest.TestCase):
    def test_builds_expected_features_and_schema(self):
        row = build_prediction_input(
            brand="Peugeot",
            model="208",
            year=2013,
            mileage_km=58_000,
            power_hp=82,
            power_cv=5,
            engine_cc=1_199,
            previous_owners=1,
            seats=5,
            doors=5,
            fuel_group="Essence",
        )
        values = row.iloc[0]
        self.assertEqual(list(row.columns), NEEDED_INPUT_COLUMNS)
        self.assertEqual(values["brand_model"], "peugeot 208")
        self.assertEqual(values["brand_origin"], "french")
        self.assertEqual(values["car_age"], REFERENCE_YEAR - 2013)
        self.assertAlmostEqual(values["km_per_year"], 58_000 / (REFERENCE_YEAR - 2013))
        self.assertEqual(values["is_premium"], 0)
        self.assertEqual(values["power_hp_missing"], 0)

    def test_unknown_numeric_fields_remain_missing_and_flagged(self):
        row = build_prediction_input(
            brand="Mercedes-Benz",
            model="Classe C",
            year=2019,
            mileage_km=None,
            power_hp=None,
            engine_cc=None,
        )
        values = row.iloc[0]
        self.assertTrue(np.isnan(values["mileage_km"]))
        self.assertTrue(np.isnan(values["mileage_log"]))
        self.assertTrue(np.isnan(values["km_per_year"]))
        self.assertEqual(values["engine_cc_missing"], 1)
        self.assertEqual(values["power_hp_missing"], 1)
        self.assertEqual(values["is_premium"], 1)

    def test_rejects_out_of_range_values(self):
        with self.assertRaises(ValueError):
            build_prediction_input(brand="Toyota", model="Yaris", year=REFERENCE_YEAR + 1)
        with self.assertRaises(ValueError):
            build_prediction_input(brand="Toyota", model="Yaris", year=2020, mileage_km=700_000)
        with self.assertRaises(ValueError):
            build_prediction_input(brand="Toyota", model="Yaris", year=2020, power_hp=900)
        with self.assertRaises(ValueError):
            build_prediction_input(brand="Toyota", model="Yaris", year=2020, mileage_km=-1)
        with self.assertRaises(ValueError):
            build_prediction_input(brand="", model="Yaris", year=2020)

    def test_zero_mileage_is_valid(self):
        row = build_prediction_input(
            brand="Toyota",
            model="Yaris",
            year=REFERENCE_YEAR,
            mileage_km=0,
        )
        self.assertEqual(row.loc[0, "mileage_km"], 0)
        self.assertEqual(row.loc[0, "mileage_log"], 0)


if __name__ == "__main__":
    unittest.main()
