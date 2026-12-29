"""Fixtures exercise validation only and never enter model training."""

import unittest
import json
from pathlib import Path
from utils.field_records import validate_record, in_state, usable_series
from models.train_model import load_measured_csv


class FieldChecks(unittest.TestCase):
    def setUp(self):
        self.row = dict(
            field_id="test",
            state="Telangana",
            crop="rice",
            measurement="crop_cut",
            source_ref="fixture-only",
            latitude="18.44",
            longitude="79.13",
            start_date="2024-06-01",
            end_date="2024-10-31",
            harvest_year="2024",
            yield_kg_ha="3500",
            field_geojson=json.dumps(
                [[79.13, 18.44], [79.131, 18.44], [79.131, 18.441]]
            ),
        )

    def test_scope(self):
        self.assertTrue(in_state(validate_record(self.row)[0]))
        self.assertFalse(in_state([[76.78, 30.73]]))
        for k, v in [
            ("measurement", "district"),
            ("source_ref", ""),
            ("state", "Punjab"),
            ("crop", "cotton"),
            ("field_geojson", "null"),
            ("yield_kg_ha", "NaN"),
        ]:
            with self.assertRaises(ValueError):
                validate_record({**self.row, k: v})

    def test_crop_coverage(self):
        with self.assertRaises(ValueError):
            usable_series(
                {"time_series": [{"date": "2024-09-01"}] * 3, "crop_probability": 0.9}
            )

    def test_regional_rows_cannot_train_field_model(self):
        with self.assertRaisesRegex(ValueError, "Missing CSV columns"):
            load_measured_csv(
                Path(__file__).parents[1] / "data/telangana_district_yield.csv"
            )
