# Telangana satellite field training

**Status, 29 December 2026** — No matched Telangana field harvests were verified for this release. No Telangana field accuracy score is claimed. See the separate [Uttarakhand satellite study](ROORKEE.md). The [field lab](https://sainithinburthi1-sketch.github.io/Rice-Yield-Prediction-Using-Machine-learning/lab.html#observed) returns observed vegetation, rainfall and soil summaries when providers succeed. The API returns null yields, null interval and `field_yield_available=false` when no eligible field model can be applied. Demo mode remains available separately.

## Public sources reviewed

| Source | Why it was excluded from field training |
|---|---|
| [DES via UPAg, India Data Portal](https://ckandev.indiadataportal.com/dataset/area-production-yield-apy) | The 622 Telangana observations are district-season averages. No surveyed parcel is identified. |
| [Karimnagar field and crop model study](https://doi.org/10.3390/agriengineering5040117) | Crop cuts are described, but the published figures and village summaries do not give a verifiable yield-to-field polygon join. The questionnaire is a form, not the completed field records. |
| [Telangana paddy mapping study](https://doi.org/10.1016/j.envc.2025.101320) | The 953 reference polygons support crop classification. Paddy presence does not measure grain harvested. |
| [IndiaRice500](https://zenodo.org/records/19678725) | A 500 m raster may cover multiple farms. Raster estimates cannot serve as measured harvest labels. |
| [Roorkee parcel dataset](https://doi.org/10.6084/m9.figshare.33158120.v1) | The study area is in Uttarakhand. |

## Record contract

[Header-only CSV template](docs/field-harvest-template.csv). One row per rice field and season. Keep completed records, coordinates and source evidence private. Do not commit them or submit them through the public website. Review data-use permissions, the underlying measurement record and coordinates before feature retrieval. The ingester sends geospatial queries to Earth Engine, Open-Meteo and soil services.

- Use a pseudonymous stable field_id, state Telangana, crop rice, measurement crop_cut or weighed_harvest, and a nonempty source_ref pointing to the supporting record. No contact information.
- Specify latitude and longitude in decimal degrees near the field, the actual start_date and end_date in YYYY-MM-DD form and harvest_year equal to the end year.
- Use measured yield_kg_ha on a consistent grain and moisture basis. Do not mix rough paddy and milled rice. Confirm the harvest sample represents the polygon. Check conversions and any crop losses against the original records.
- field_geojson is a CSV-quoted JSON list of longitude/latitude pairs or a GeoJSON Polygon with one ring. Never invent boundaries around points. The approximate state screen uses [geoBoundaries IND ADM1](https://www.geoboundaries.org/api/current/gbOpen/IND/ADM1/), DataMeet India community, [CC BY 2.5 India](https://creativecommons.org/licenses/by/2.5/in/). Only Telangana was extracted and coordinates rounded to five decimal places. This vertex check cannot establish parcel ownership or resolve border uncertainty.
- The import rejects duplicate field IDs or identical vertex sets for the same dates, simulated providers, low cropland evidence, fewer than three satellite dates and incomplete weather. The provenance marker identifies the expected pipeline. It cannot independently authenticate measurements.

## Private training

Use a private working directory under backend/data/private, Python 3.12 and the Earth Engine authentication described in BACKEND_DEPLOYMENT.md. From backend run the following only after obtaining and reviewing source records.

```bash
pip install -r requirements-gee.txt
python -m models.build_measured_dataset data/private/harvests.csv data/private/aligned.csv
python -m models.train_model --csv data/private/aligned.csv --output data/private/measured.joblib
```

Inspect the rejection report before training. The existing training split needs at least 30 accepted rows in each of training, calibration and test. Calibration uses the penultimate harvest year, testing the latest and training all earlier years. Verify new-site performance independently because the same farms may recur over time. Review the baseline, error, coverage and geographic scope before deployment. Deploy only a trusted artifact with RICE_MODEL_PATH, never a file downloaded from an untrusted source. Use a build command that installs dependencies without running the demo trainer. Confirm satellite_field_ready in /health and check observed responses for telangana_rice_field_v1. Technical readiness alone does not establish field accuracy.
