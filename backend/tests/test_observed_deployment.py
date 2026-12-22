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

class CredentialParsing(unittest.TestCase):
    def test_project_number_uses_json_project_id(self):
        import json
        from services.gee_service import _decode_service_account
        sample = {"type": "service_account", "project_id": "test-project", "client_email": "example@example.invalid",
                  "private_key": "fake-test-only", "token_uri": "https://oauth2.googleapis.com/token"}
        _, project = _decode_service_account(json.dumps(sample), "123456789012")
        self.assertEqual(project, "test-project")
        with self.assertRaises(ValueError):
            _decode_service_account("{}", "test-project")
        with self.assertRaises(json.JSONDecodeError):
            _decode_service_account("not JSON", "test-project")

    def test_render_secret_file_takes_precedence(self):
        import json
        import tempfile
        from pathlib import Path
        from services.gee_service import _load_service_account_document
        sample = {"type": "service_account", "project_id": "test-project", "client_email": "example@example.invalid",
                  "private_key": "fake-test-only", "token_uri": "https://oauth2.googleapis.com/token"}
        with tempfile.TemporaryDirectory() as tempdir:
            key_file = Path(tempdir) / "service-account.json"
            key_file.write_text(json.dumps(sample), encoding="utf-8-sig")
            with patch("services.gee_service.RENDER_SERVICE_ACCOUNT_FILE", str(key_file)), patch.dict(
                "os.environ", {"GEE_SERVICE_ACCOUNT_JSON": "bad pasted data", "GEE_PROJECT": "917739950984"}, clear=True
            ):
                self.assertEqual(_load_service_account_document(), (sample, "test-project"))

    def test_explicit_file_missing_does_not_fall_back(self):
        from services.gee_service import _load_service_account_document
        with patch.dict("os.environ", {"GEE_SERVICE_ACCOUNT_KEY": "/missing/test-key.json"}, clear=True):
            with self.assertRaises(FileNotFoundError):
                _load_service_account_document()

    def test_safe_diagnostic_codes(self):
        from services.gee_service import _classify_auth_failure
        cases = [
            ("User does not have serviceusage.services.use permission on project", "initialize", "service_usage_permission_missing"),
            ("Project example is not registered to use Earth Engine", "initialize", "earth_engine_project_not_registered"),
            ("Earth Engine API has not been used in project before or it is disabled", "initialize", "earth_engine_api_disabled"),
            ("invalid_grant: Invalid JWT Signature", "initialize", "service_account_token_rejected"),
            ("Project not found", "initialize", "cloud_project_invalid"),
            ("403 permission denied", "initialize", "earth_engine_permission_denied"),
            ("connection timed out", "initialize", "earth_engine_connection_failed"),
            ("bad key secret never returned", "credential", "invalid_service_account_key"),
            ("unclassified private response", "initialize", "authentication_failed"),
        ]
        for message, stage, expected in cases:
            with self.subTest(expected=expected):
                self.assertEqual(_classify_auth_failure(RuntimeError(message), stage), expected)

    def test_successful_retry_recovers_without_restart(self):
        from services import gee_service
        with patch.object(gee_service, "GEE_AVAILABLE", True), patch.object(gee_service, "GEE_ACTIVE", False), patch.object(
            gee_service, "initialize_gee", side_effect=[False, True]
        ) as init:
            self.assertFalse(gee_service.retry_gee_authentication())
            self.assertTrue(gee_service.retry_gee_authentication())
            self.assertTrue(gee_service.retry_gee_authentication())
            self.assertEqual(init.call_count, 2)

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
