# Deploy observed-data API

The portal at https://sainithinburthi1-sketch.github.io/Rice-Yield-Prediction-Using-Machine-learning/ is already hosted. Render hosts the separate Python FastAPI backend. The free plan can sleep, and the first request may be slow. The field model is still trained on synthetic targets; observed satellite/weather/soil inputs are not proof of field-level yield accuracy.

## 1. Earth Engine access

Register a Google Cloud project for your actual use case (a noncommercial portfolio/research project if eligible), enable the Earth Engine API, and complete required verification. Official guide: https://developers.google.com/earth-engine/guides/access. Do not misrepresent commercial eligibility.

Create a dedicated service account in that registered project. Grant the least-privilege Earth Engine Resource Viewer and, as required, Service Usage Consumer roles. Follow https://developers.google.com/earth-engine/guides/service_account. Where keyless workload identity is supported, prefer it. For this Render blueprint, the alternative is a dedicated service-account JSON key. Keep the key private; store the JSON only in a Render Secret File or secret environment variable, never GitHub, browser settings, or a chat.

## 2. Render deployment

Connect and choose the existing GitHub repository in Render. Create a Blueprint using root `render.yaml` or manually create a Python web service:

| Setting | Value |
|---|---|
| Branch | main |
| Root directory | backend |
| Instance type | free (portfolio prototype) |
| Build command | `pip install -r requirements-gee.txt && python -m models.train_model` |
| Start command | `uvicorn main:app --host 0.0.0.0 --port $PORT` |
| Health check | `/health` |

Set `GEE_PROJECT` to your registered Cloud project ID. For the existing Render service, use **Environment → Secret Files → Add file**, name the file exactly `service-account.json`, and paste the entire original downloaded Google JSON key into Contents. Save changes and deploy. The backend automatically reads `/etc/secrets/service-account.json` before the environment variable, so a malformed old environment value will not interfere. Alternatively set `GEE_SERVICE_ACCOUNT_JSON` to the full JSON key. For non-Render deployments an explicit `GEE_SERVICE_ACCOUNT_KEY` file path takes highest precedence. Never paste a key in GitHub or chat. Official instructions: https://render.com/docs/configure-environment-variables#secret-files. `CORS_ORIGINS=https://sainithinburthi1-sketch.github.io` restricts browser cross-origin requests to the portal. Do not confuse CORS with authentication. The public observed endpoint is globally limited to four requests per minute per worker by default; keep Earth Engine quota and billing limits appropriate for your project.

Render guide: https://render.com/docs/deploy-fastapi

## 3. Verify and connect

Visit the backend's HTTPS `/health` endpoint. Require `status: ok` and `earth_engine_authenticated: true`. The public portal defaults to https://ricesense-api.onrender.com. Open Backend settings and test connection (or override the base URL for another deployment). If health reports `invalid_service_account_json` or `invalid_service_account_document`, use the Secret File approach above with the complete Google-generated JSON key, not its filename, a project number, service account email, or the private key string alone. If it reports `credential_file_unreadable`, check the filename and configured path. A numeric GEE_PROJECT is resolved using the actual project_id in the validated service-account document. Then submit a known rice field boundary and a completed historical season in Observed data mode. Verify that the result reports `vegetation: GEE`, `weather: open-meteo`, `soil: soilgrids`. Provider failures must return an error rather than masquerading as observations. Actual Earth Engine calls need authentication and cannot be verified by mock unit tests alone.

SoilGrids250m v2.0 means are retrieved via the official Earth Engine assets, thickness-weighted over 0–30 cm, with the same unit conversion as REST. See https://docs.isric.org/globaldata/soilgrids/access_on_gee.html. REST remains a fallback when available, not a replacement with simulations.

## Troubleshooting authentication

The public health check reports a fixed diagnostic code, not sensitive Google error contents. If the key document is accepted but authentication fails, check the registered project, Earth Engine API, and permissions before generating another key:

| Health status | Suggested action |
|---|---|
| `earth_engine_project_not_registered` | Complete the Earth Engine registration for the Cloud project and its appropriate usage category. |
| `earth_engine_api_disabled` | Enable the Earth Engine API on the registered Cloud project. |
| `service_usage_permission_missing` | Grant the dedicated service account Service Usage Consumer on that project. |
| `earth_engine_permission_denied` | Check the service account's Earth Engine Resource Viewer and Service Usage Consumer roles. |
| `cloud_project_invalid` | Set GEE_PROJECT to the exact project ID from the JSON or its project number. |
| `invalid_service_account_key` / `service_account_token_rejected` | Verify the key is an intact, active Google-generated service account key. |
| `earth_engine_connection_failed` | Check Render and Google service availability, then retry deployment. |
| `authentication_failed` | Review the sanitized Render logs and verify project access. |

Official role reference: https://developers.google.com/earth-engine/guides/access_control.

### After modifying IAM roles

A running backend can have a stale failed authentication state. Version 2.0.1 retries failed Earth Engine initialization once per minute while the service is running. For changed environment variables or secret files, deploy the latest commit from the Render Dashboard so the service receives the new configuration. Inspect `/health`: it reports the release version, shortened Render commit SHA when available, credential source (file/environment/default), fixed authentication stage and sanitized error type. It never returns secrets or raw Google exception messages. If the public version remains older than 2.0.1, choose Manual Deploy → Deploy latest commit on the existing Render service.

## Verified deployed smoke test

On 22 December 2026 the live API version 2.0.1 authenticated successfully using the Render Secret File, and the public portal returned an observed-input prediction with all three required provider labels. See the [README live smoke test](README.md#live-observed-data-smoke-test-22-december-2026) for the historical dates, approximate sample geometry context, displayed estimates and limitations. This is an integration check, not an accuracy evaluation.
