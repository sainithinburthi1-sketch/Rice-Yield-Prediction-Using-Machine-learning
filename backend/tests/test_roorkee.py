import json
import unittest
from unittest.mock import patch
from fastapi.testclient import TestClient
from main import app
from services import roorkee
from models.roorkee import ROOT, features
import numpy as np


class RoorkeeTests(unittest.TestCase):
    def setUp(self):
        self.rows = json.loads((ROOT.parent / "docs/roorkee-examples.json").read_text())
        self.client = TestClient(app)
        self.req = {"region": "Roorkee", "season": "Kharif 2024"}
        self.url = "/satellite/roorkee"

    def test_matched(self):
        m = roorkee.MODEL
        self.assertEqual(m, json.loads((ROOT.parent / "docs/roorkee.json").read_text()))
        self.assertEqual(len(self.rows), 15)
        for row in self.rows:
            obs = dict(zip(m["dates"], row["ndvi"]))
            result = self.client.post(self.url, json=dict(self.req, observations=obs))
            self.assertEqual(result.status_code, 200, result.text)
            x = features(np.array(row["ndvi"]))
            self.assertAlmostEqual(
                result.json()["yield_kg_ha"],
                m["base"] + np.dot(x - m["means"], m["weights"]),
            )
        self.assertAlmostEqual(
            np.mean([abs(r["actual"] - r["field"]) for r in self.rows]),
            m["field_cv"]["mae"],
            delta=1,
        )

    def test_fail_closed(self):
        for change in [
            {},
            {"observations": {}},
            {"region": "Telangana"},
            {"season": "Rabi 2024"},
            {"observations": dict.fromkeys(roorkee.MODEL["dates"], 0.1)},
            {"field": [[79, 18], [79.001, 18], [79, 18.001]], "rice_confirmed": True},
        ]:
            self.assertEqual(
                self.client.post(self.url, json={**self.req, **change}).status_code, 422
            )

    @patch("main.allow_observed_request", return_value=True)
    @patch("services.roorkee.satellite_series")
    def test_polygon(self, fetch, allowed):
        body = dict(
            self.req,
            field=[[77.92, 29.96], [77.921, 29.96], [77.921, 29.961]],
            rice_confirmed=True,
        )
        fetch.return_value = {}
        self.assertEqual(self.client.post(self.url, json=body).status_code, 422)
        fetch.return_value = dict(zip(roorkee.MODEL["dates"], self.rows[0]["ndvi"]))
        self.assertEqual(
            self.client.post(self.url, json=body).json()["input_source"], "Earth Engine"
        )
