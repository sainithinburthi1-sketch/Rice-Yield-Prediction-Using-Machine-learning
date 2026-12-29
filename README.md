# RiceSense • Measured harvest forecasts

[Open the live portal](https://sainithinburthi1-sketch.github.io/Rice-Yield-Prediction-Using-Machine-learning/) · [Data, metrics, limitations and retraining](HARVEST.md)

The default district model uses only Telangana Kharif and Rabi harvests. [Download the 622 records](backend/data/telangana_district_yield.csv). The plant-height models use separate Indian trials. The satellite lab remains experimental.

## Satellite lab and Telangana research

A precision-agriculture research prototype with a map-based interface, crop-field
polygon drawing, satellite, weather and soil features, and a regression pipeline.

The synthetic field model is separate from the measured Telangana district model.

## RiceSense web portal

**Satellite lab:** [RiceSense Lab](https://sainithinburthi1-sketch.github.io/Rice-Yield-Prediction-Using-Machine-learning/lab.html) — publicly accessible demo and observed-data research portal.

The static portal is in `docs/` and is published using the dedicated GitHub Pages workflow in `.github/workflows/pages.yml`. It is deployed from `main`; use Settings → Pages → GitHub Actions as the source. The workflow tests browser inference before publishing.

Demo mode runs the exported StandardScaler and MLP model in the browser (18 editable simulated features). The public district research chart and CSV use reported harvest data; the field model remains synthetic-trained and unvalidated. Prediction history stays in your browser. Observed mode uses the deployed HTTPS FastAPI backend by default; check its connection in Backend settings. No simulated fallback is accepted as observed data.

Regenerate the demo model after training with `cd backend && python -m models.export_portal_model`. Test browser inference parity with `node --test portal_tests/test.mjs` from the repository root.

## Quick start (Python 3.12 and Node 24)

Terminal 1:
```bash
cd backend
python -m venv .venv
# Windows PowerShell: .venv\Scripts\Activate.ps1
# Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt
python -m models.train_model
uvicorn main:app --reload --port 8000
```

Terminal 2:
```bash
cd frontend
npm ci
npm run dev
```

Open http://localhost:5173. FastAPI interactive docs: http://localhost:8000/docs.
Demo mode runs without Earth Engine or other live data providers; the map may still
require external basemap tiles. You can also use `make install`, `make backend`,
and `make frontend` in separate terminals.

## Deployment

Run `docker compose up --build` at the repository root and visit
http://localhost:8080. The frontend uses Nginx to proxy `/api` to FastAPI;
no browser request to localhost:8000 is needed in production. For independent
hosting, set build-time `VITE_API_URL` to the deployed HTTPS backend and set
backend `CORS_ORIGINS` to your exact frontend origin. Docker build and
authenticated live-service access require network and provider configuration.


### Observed-data cloud deployment (Render)

**Deployed API:** [RiceSense API health](https://ricesense-api.onrender.com/health) · [API documentation](https://ricesense-api.onrender.com/docs). The portal defaults to this backend. The health endpoint separately reports Earth Engine authentication; observed predictions are enabled only when genuine provider data are available. The free instance can sleep between requests.

[![Deploy to Render](https://render.com/images/deploy-to-render-button.svg)](https://render.com/deploy?repo=https://github.com/sainithinburthi1-sketch/Rice-Yield-Prediction-Using-Machine-learning)

Use the checked-in [Render blueprint](render.yaml) and [backend deployment guide](BACKEND_DEPLOYMENT.md). The service requires an approved Earth Engine project and private service account credentials in the hosting environment. SoilGrids uses the official Earth Engine assets first, with REST as a fallback. Public observed requests are limited per worker. The portal is still a synthetic-trained field-model prototype; real covariates do not validate field yield accuracy.

#### Live observed-data smoke test (22 December 2026)

The deployed backend release 2.0.1 (commit `4390287b733e`) reported successful Earth Engine authentication. A prediction was submitted through the public GitHub Pages portal for a historical sample around a GPS-located paddy site documented in the [APEDA 2023 basmati crop survey, page 30](https://apeda.gov.in/sites/default/files/product/Basmati_Crop_survey_Report_5_Season_2023.pdf#page=30).

| Check | Verified result |
|---|---|
| Historical dates | 2023-07-01 to 2023-10-31 |
| Data sources | Earth Engine Sentinel-2, Open-Meteo historical weather, SoilGrids |
| Model estimate | 22.0 q/acre (5,436 kg/ha) |
| Mean NDVI / seasonal rainfall / soil pH | 0.48 / 582 mm / 7.8 |
| Prediction interval | Not available (no field-calibrated interval) |

The sample center was latitude 28.360672, longitude 78.133324. The test used an approximate rectangular area around the documented GPS point (not a surveyed field boundary). This verifies successful retrieval of observed inputs and end-to-end inference, not the correctness of the estimated yield. The actual harvested yield was not available, and the deployed model remains trained on synthetic targets. Provider availability and data revisions can change future results.

## Data modes

- **Demo:** simulations only; synthetic model evaluation is not field accuracy.
- **Observed historical inputs:** requires a completed historical season (30–240 days),
  a drawn polygon, user confirmation that it contains rice, valid satellite
  observations, complete weather, and soil properties. It estimates general crop
  probability using Dynamic World; a low score blocks the estimate. This is a
  heuristic cropland screen, not rice-species identification. Flooded rice may
  be missed; field verification is still necessary. If providers fail, the API
  rejects the request instead of silently substituting simulated data. Historical
  inputs do not make a synthetic-trained model field-validated.

Enable Google Earth Engine for observed mode:
```bash
cd backend
pip install -r requirements-gee.txt
# Run the following in Python (requires approved Earth Engine access):
# import ee
# ee.Authenticate()
# ee.Initialize(project="YOUR_CLOUD_PROJECT")
```
Set GEE_PROJECT in the backend environment; optional service account credentials can
be passed securely via GEE_SERVICE_ACCOUNT_KEY (local file path), GEE_SERVICE_ACCOUNT_JSON
(secret environment variable), or the Render secret file service-account.json.
Never commit credentials. For Docker set INSTALL_GEE=true before building and mount
credentials securely into the backend container, with the path stored in
GEE_SERVICE_ACCOUNT_KEY. A registered Earth Engine project and internet access are required.
SoilGrids and Open-Meteo availability is external to this project.

## Telangana district evaluation

The district model covers 32 Telangana districts for both Kharif and Rabi. Observations end in 2024–25. The 2025–26 values are backdated forecasts. The statewide advance estimate is displayed separately. [Source attribution and validation](HARVEST.md).

Run `python -m models.train_regional_model` from backend. On 128 rolling comparisons for 2023–24 and 2024–25, mean absolute error fell from 274.85 to 220.76 kg/ha. The improvement was concentrated in 2023–24. R² across both years was 0.5059. Use only for research.

## Field model: real-data training workflow

The default 18-feature model learns from generated targets. Its preprocessing
pipeline fits only the training split; separate calibration and test partitions
report MAE, RMSE, R² and residual interval coverage. No interval is shown for
observed inputs if the model was calibrated only on synthetic data.

To train using actual field harvests, prepare a CSV with:
`latitude,longitude,start_date,end_date,harvest_year,yield_kg_ha,field_geojson`.
The last column is a CSV-quoted JSON array of [longitude, latitude] vertices.

```bash
cd backend
python -m models.build_measured_dataset data/private/harvests.csv data/private/aligned.csv
python -m models.train_model --csv data/private/aligned.csv --output models/measured.joblib
# Set RICE_MODEL_PATH to the absolute path of the measured.joblib artifact, then restart API.
```

The ingester excludes failures and records rejected rows. At least three harvest
years and 30 records per chronological training, calibration and test partition
are required. Keep private field data outside git. Use only trusted local joblib
artifacts; never deserialize an untrusted model. The legacy .pkl files are not used
by this version.

## Features, units, and quality checks

| Feature | Input / units |
|---|---|
| NDVI, EVI, LSWI | Sentinel-2 scaled reflectance, cloud/shadow-masked, field aggregation |
| Temperature, humidity | °C and % |
| Rainfall | mm over season; rainy days >1 mm |
| Solar energy | MJ/m²/day |
| Clay, sand, silt, soil organic carbon | mass % |
| pH, bulk density | pH units, g/cm³ |
| Target yield | q/acre; 1 q/acre ≈ 247.105 kg/ha |

SoilGrids 0–5, 5–15 and 15–30 cm layers are thickness-weighted; SoilGrids is a
modeled regional soil product, not in-field sampling. Weather and soil use
the approximate field center, not plot measurement. Sentinel-2 image coverage,
pixel quality, rice variety, irrigation, nutrients, pests, and management
remain limitations. Do not use demonstration outputs for farming decisions.

Data documentation: [Sentinel-2 SR Harmonized](https://developers.google.com/earth-engine/datasets/catalog/COPERNICUS_S2_SR_HARMONIZED),
[Dynamic World](https://developers.google.com/earth-engine/datasets/catalog/GOOGLE_DYNAMICWORLD_V1),
[SoilGrids units and depths](https://docs.isric.org/globaldata/soilgrids/SoilGrids_faqs_01.html),
[Open-Meteo archive](https://open-meteo.com/en/docs/historical-weather-api).

## API and tests

- POST `/predict`: coordinates, dates, mode, polygon and rice confirmation.
- GET `/health`: model readiness (503 if unavailable).
- GET `/research/benchmark`: real regional research metrics.
- GET `/vegetation`, `/weather`, `/soil`, `/ndvi-tile`: source-specific utilities.
- GET `/example-locations`: illustrative map markers, not verified yield statistics.

```bash
cd backend
python -m unittest discover -s tests -v
cd ../frontend
npm test
npm run build
```

CI runs test, training and frontend build jobs. Tests exercise input validation,
unit conversion, polygon validation, synthetic mode, provider failure, and
the distinction between input provenance and model accuracy.
