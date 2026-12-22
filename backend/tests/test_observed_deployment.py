import unittest
from unittest.mock import patch, AsyncMock
from services.soil_service import _parse_soilgrids_gee_values, fetch_soil_data
from main import allow_observed_request, _observed_calls

class SoilGridsGEE(unittest.IsolatedAsyncioTestCase):
    def sample_values(self):
        values={"clay":300,"sand":400,"silt":300,"soc":120,"phh2o":65,"bdod":135}
        return {f"{prop}_{d}":raw for prop,raw in values.items() for d in ("0-5cm","5-15cm","15-30cm")}

    def test_physical_units(self):
        sample=self.sample_values()
        sample["clay_0-5cm"]=100
        sample["clay_5-15cm"]=200
        sample["clay_15-30cm"]=300
        s=_parse_soilgrids_gee_values(sample)
        self.assertAlmostEqual(s["clay"],23.333,places=3)
        self.assertEqual(s["organic_carbon"],1.2)
        self.assertEqual(s["ph"],6.5)
        self.assertEqual(s["bulk_density"],1.35)
        self.assertEqual(s["source"],"soilgrids")

    def test_missing_depth_is_rejected(self):
        sample=self.sample_values()
        sample.pop("soc_0-5cm")
        with self.assertRaises(ValueError):
            _parse_soilgrids_gee_values(sample)

    async def test_gee_path_preferred_when_ready(self):
        expected=_parse_soilgrids_gee_values(self.sample_values())
        with patch("services.gee_service.GEE_ACTIVE", True), patch("services.soil_service._fetch_soilgrids_gee", return_value=expected):
            self.assertEqual(await fetch_soil_data(17,80),expected)

class PublicQuota(unittest.TestCase):
    def test_global_limit(self):
        _observed_calls.clear()
        try:
            with patch.dict("os.environ",{"OBSERVED_REQUESTS_PER_MINUTE":"2"}):
                self.assertTrue(allow_observed_request())
                self.assertTrue(allow_observed_request())
                self.assertFalse(allow_observed_request())
        finally:
            _observed_calls.clear()
