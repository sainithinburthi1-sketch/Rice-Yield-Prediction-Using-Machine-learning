import json
from pathlib import Path
import unittest
from unittest.mock import patch, AsyncMock
import httpx
from fastapi.testclient import TestClient
from main import app
from services.harvest import MODELS
from services.provider_http import get_data


class HarvestTests(unittest.TestCase):
    def test_measured(self):
        client = TestClient(app)
        self.assertEqual(
            MODELS,
            json.loads((Path(__file__).parents[2] / "docs/harvest.json").read_text()),
        )
        for name, model in MODELS.items():
            result = client.post(
                "/harvest", json={"model": name, "inputs": model["means"]}
            ).json()
            self.assertAlmostEqual(result["yield_kg_ha"], model["base"])
            self.assertNotEqual(result["training_source"], "synthetic")
            for bad in ([], [-1], [1000000], [40, 45]):
                self.assertEqual(
                    client.post(
                        "/harvest", json={"model": name, "inputs": bad}
                    ).status_code,
                    422,
                )


class CacheTests(unittest.IsolatedAsyncioTestCase):
    @patch.dict("os.environ", {}, clear=True)
    async def test_retry_and_cache(self):
        ok = httpx.Response(
            200, json={"x": 1}, request=httpx.Request("GET", "https://example.org")
        )
        with patch(
            "httpx.AsyncClient.get",
            new=AsyncMock(side_effect=[httpx.ConnectError("offline"), ok]),
        ) as call:
            (await get_data("example", {}, 1))["x"] = 3
            self.assertEqual(await get_data("example", {}, 1), {"x": 1})
            self.assertEqual(call.await_count, 2)


class PaddyTests(unittest.TestCase):
    def test_screen(self):
        from services.gee_service import paddy_signal

        series = [dict(evi=0.1, lswi=0.2, ndvi=v) for v in [0.1, 0.15, 0.4, 0.55]]
        self.assertEqual(paddy_signal(series, None), "insufficient evidence")
        self.assertEqual(paddy_signal(series, 1), "inconclusive")
        self.assertEqual(paddy_signal(series, 4), "compatible with flooded paddy")


class TelanganaTests(unittest.TestCase):
    def test_past_only(self):
        from models.train_regional_model import read, fit_model

        data = read()
        before = fit_model(data, 2024)
        for series in data.values():
            series[2024] = 9999
        self.assertEqual(before, fit_model(data, 2024))

    def test_season_reference(self):
        client = TestClient(app)
        for season, params in MODELS["district"]["seasonal"].items():
            reply = client.post(
                "/harvest",
                json=dict(model="district", season=season, inputs=params["means"]),
            ).json()
            self.assertEqual(reply["season"], season)
            self.assertAlmostEqual(reply["yield_kg_ha"], params["base"])
            self.assertEqual(reply["forecast_year"], "2025-26")
        self.assertEqual(
            client.post(
                "/harvest",
                json=dict(model="district", season="Summer", inputs=[3000] * 3),
            ).status_code,
            422,
        )
