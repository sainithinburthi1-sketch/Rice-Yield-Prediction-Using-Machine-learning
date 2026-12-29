import unittest
from unittest.mock import patch, AsyncMock
import numpy as np
from fastapi.testclient import TestClient
from main import app
from services import prediction_service as prediction
from services.soil_service import _parse_soilgrids_response, _simulate_soil_data
from services.weather_service import _simulate_weather
from services.gee_service import _simulate_vegetation_indices
from utils.feature_engineering import ALL_FEATURES, assemble_feature_vector, aggregate_weather
from utils.geometry import validate_field


class UnitTests(unittest.TestCase):
    def test_soil_units(self):
        specs = {"clay": (300,10), "sand": (400,10), "silt": (300,10),
                 "soc": (120,10), "phh2o": (65,10), "bdod": (135,100)}
        data = {"properties": {"layers": [{"name": name, "unit_measure":{"d_factor":factor},
            "depths":[{"label":depth, "values":{"mean":value}} for depth in
                       ["0-5cm","5-15cm","15-30cm"]]} for name,(value,factor) in specs.items()]}}
        soil = _parse_soilgrids_response(data)
        self.assertEqual(soil["clay"], 30)
        self.assertEqual(soil["organic_carbon"], 1.2)
        self.assertEqual(soil["ph"], 6.5)
        self.assertEqual(soil["bulk_density"], 1.35)
        data["properties"]["layers"].pop()
        with self.assertRaises(ValueError):
            _parse_soilgrids_response(data)

    def test_zeros_and_nonfinite(self):
        values = dict.fromkeys(ALL_FEATURES, 0)
        self.assertTrue((assemble_feature_vector(values, {}, {}) == 0).all())
        values["ndvi_mean"] = float("nan")
        with self.assertRaises(ValueError):
            assemble_feature_vector(values, {}, {})

    def test_weather_units(self):
        weather = _simulate_weather(17,80,"2024-06-01","2024-10-31")
        solar = aggregate_weather(weather)["solar_rad_mean"]
        self.assertTrue(10 < solar < 35)
        weather["hourly"]["temperature_2m"][0] = None
        with self.assertRaises(ValueError):
            aggregate_weather(weather)

    def test_field_geometry(self):
        field = [[80,17],[80.001,17],[80.001,17.001],[80,17.001]]
        self.assertEqual(len(validate_field(field,17,80)),4)
        with self.assertRaises(ValueError):
            validate_field([field[i] for i in (0,2,1,3)],17,80)


class FakePipeline:
    def predict(self, features):
        return np.array([12.0])


class ApiTests(unittest.TestCase):
    def setUp(self):
        self.bundle = {"pipeline": FakePipeline(), "metadata": {
            "training_source":"synthetic", "interval":{"radius_q_acre":2.0},
            "test_metrics":{"mae_q_acre":1.5,"r2":.8}}}
        self.request = {"latitude":17,"longitude":80,"start_date":"2024-06-01",
                        "end_date":"2024-10-31","mode":"demo"}
        self.client = TestClient(app)   # no startup or real network calls
        self.patch = patch.object(prediction,"_bundle",self.bundle)
        self.patch.start()
        self.addCleanup(self.patch.stop)

    def test_demo_response(self):
        with patch("services.weather_service.fetch_weather_data", side_effect=AssertionError("network called")):
            result = self.client.post("/predict",json=self.request)
        self.assertEqual(result.status_code,200,result.text)
        body = result.json()
        self.assertEqual(body["data_sources"],dict.fromkeys(["vegetation","soil","weather"],"simulated"))
        self.assertEqual(body["confidence_interval"],{"low":10.0,"high":14.0})
        self.assertEqual(body["mode"],"demo")

    def test_invalid_request(self):
        for changed in ({"end_date":"2024-06-02"},{"latitude":100},{"end_date":"2025-10-31"}):
            result = self.client.post("/predict",json={**self.request,**changed})
            self.assertIn(result.status_code,(400,422))

    def test_observed_requires_field(self):
        result = self.client.post("/predict",json={**self.request,"mode":"observed"})
        self.assertEqual(result.status_code,400)

    def test_observed_rejects_fallback(self):
        req = {**self.request,"mode":"observed","rice_confirmed":True,
               "field":[[80,17],[80.001,17],[80.001,17.001]]}
        with patch("services.gee_service.fetch_vegetation_indices",return_value={"source":"simulated"}), \
             patch("services.weather_service.fetch_weather_data",new=AsyncMock(return_value={"source":"open-meteo"})), \
             patch("services.soil_service.fetch_soil_data",new=AsyncMock(return_value={"source":"soilgrids"})):
            result = self.client.post("/predict",json=req)
        self.assertEqual(result.status_code,503)

    def test_observed_skips_synthetic_model(self):
        self.bundle["pipeline"]=None
        self.assertFalse(self.client.get("/health").json()["satellite_field_ready"])
        req = {**self.request,"mode":"observed","rice_confirmed":True,
               "field":[[80,17],[80.001,17],[80.001,17.001]]}
        veg = _simulate_vegetation_indices(17,80,"2024-06-01","2024-10-31")
        veg.update(source="GEE",crop_probability=.7)
        weather = _simulate_weather(17,80,"2024-06-01","2024-10-31")
        weather.update(source="open-meteo")
        soil = _simulate_soil_data(17,80)
        soil.update(source="soilgrids")
        with patch("services.gee_service.fetch_vegetation_indices",return_value=veg), \
             patch("services.weather_service.fetch_weather_data",new=AsyncMock(return_value=weather)), \
             patch("services.soil_service.fetch_soil_data",new=AsyncMock(return_value=soil)):
            result = self.client.post("/predict",json=req)
        self.assertEqual(result.status_code,200,result.text)
        self.assertIsNone(result.json()["confidence_interval"])
        self.assertFalse(result.json()["field_yield_available"])
        self.assertIsNone(result.json()["yield_quintals_per_acre"])
        self.assertIn("ndvi_mean",result.json()["vegetation_stats"])

    def test_health_unavailable(self):
        with patch.object(prediction,"_bundle",None):
            self.assertEqual(self.client.get("/health").status_code,503)

    def test_public_benchmark(self):
        self.assertEqual(self.client.get("/research/benchmark").json()["records"],622)
        self.assertEqual(self.client.get("/research/benchmark").json()["state"],"Telangana")
