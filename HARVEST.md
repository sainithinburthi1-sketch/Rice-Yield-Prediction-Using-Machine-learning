# Measured harvest models

[Forecast portal](https://sainithinburthi1-sketch.github.io/Rice-Yield-Prediction-Using-Machine-learning/) · [Experimental satellite lab](https://sainithinburthi1-sketch.github.io/Rice-Yield-Prediction-Using-Machine-learning/lab.html)

The homepage and POST /harvest use frozen Ridge models. No generated yield enters these models. Each reports kg/ha and an empirical range based on the 90th percentile of absolute calibration errors. These wide ranges have no guaranteed coverage on a new farm. Predictions are research estimates. Do not use them for lending, insurance, input purchases or harvest commitments.

## Data and evaluation

### District forecast

[India Agriculture Crop Production](https://www.kaggle.com/datasets/pyatakov/india-agriculture-crop-production) is a third-party compilation of Indian crop statistics. [Official APY catalog](https://data.gov.in/catalog/district-wise-season-wise-crop-production-statistics-0). The compilation has not been independently audited. Use Telangana rice only, Kharif and Rabi separately, 2013–14 through 2019–20. Exclude Daman and Dadra and Nagar Haveli rows mislabeled Telangana. Require 100+ hectares and positive yields up to 12,000 kg/ha. Divide tonnes by hectares and multiply by 1,000. Retain historical names as recorded. The 299 records have 34 distinct district labels, which do not necessarily represent current boundaries. Reorganization can change yields even when a name is unchanged.

Use three prior consecutive years of the same district and season. Only 106 complete windows across 28 district labels qualify. Fit on 34 windows with target years 2016–17 and 2017–18, calibrate on 17 in 2018–19, and evaluate on 55 in 2019–20. Both seasons of a district stay together for geographic validation. The 37 presets use 2017–19 start years within training bounds to illustrate a 2020–21 forecast. No recent yields are implied.

| Method | Test MAE kg/ha |
|---|---:|
| Training mean | 419.09 |
| Previous year | 438.12 |
| Ridge (served) | 386.63 |
| XGBoost | 458.62 |
| LightGBM | 419.09 |
| CatBoost | 429.95 |

Ridge test R² is −0.4437. It improves on the previous year but performs poorly relative to the held-out mean. Small samples and changing district boundaries limit generalization. Linear SHAP contributions equal each coefficient times the difference from the training mean. They are associations only.

### Rice trials

Yadav, R., Reddy, K. N., & Baidya Roy, S. (2025). [Indian rice crop site-scale experimental data from 1970 to 2020](https://doi.org/10.5281/zenodo.14915853). [Source workbooks](https://github.com/KNR8070/Indian_Rice_cropdata-/tree/de1920f2c437e94245b406b986f78f8b2a324146).

Use matching trial event and treatment headers within a growth cycle. Link mean plant height at 30, 60 or 90 days after sowing or transplanting to measured harvest grain yield. Convert q/ha, t/ha, kg/ha and g/m² to kg/ha. Exclude ambiguous units, years after 2020, heights outside 5–200 cm and yields outside 300–12,000 kg/ha. Deduplicate identical year/site/height/yield tuples per stage. These are treatment summaries, sometimes overlapping across stages, not independent farms. Some workbook units appear questionable. No unit is silently relabelled. Variety, fertilizer and irrigation coding differs by experiment and is not harmonized. Farm notes are local metadata only.

Fit before 2008, calibrate 2008–12, test 2013–20. Each row below represents a separate one-input model.

| Day | Fit / calibration / test | Test MAE kg/ha | Mean baseline | Geographic MAE |
|---|---|---:|---:|---:|
| 30 | 214 / 52 / 61 | 1911.10 | 2080.09 | 2087.38 |
| 60 | 138 / 52 / 79 | 1176.72 | 1324.73 | 1156.81 |
| 90 | 140 / 44 / 73 | 1472.97 | 1785.96 | 1472.35 |

Geographic evaluation refits across five folds grouped by site code or state/district, retaining the temporal cutoffs. District geographic MAE was 365.48 kg/ha. Site holdouts do not control for all geographic overlap. Trial test coverage was 100% for very broad ranges, district coverage was 87.3%. Coverage is not prediction accuracy. Trial performance is weak, especially at day 30. Inputs beyond the training range are rejected. Validation errors above include all held-out rows, even those beyond the interactive bounds.

## Reproduce

Download the Kaggle ZIP without extracting it. The trainer checks the CSV hash. Use Python 3.12 from the repository root.

```bash
git clone https://github.com/KNR8070/Indian_Rice_cropdata-.git trials
git -C trials checkout de1920f2c437e94245b406b986f78f8b2a324146
pip install -r backend/requirements.txt openpyxl==3.1.5 xgboost-cpu==3.5.0 lightgbm==4.7.0 catboost==1.2.10
cd backend
python -m models.harvest /path/to/archive.zip ../trials
cd ..
node --test portal_tests/test.mjs
cd backend
python -m unittest discover -s tests
```

The trainer exports coefficients, bounds and metrics into backend/data and docs. No raw experimental workbooks are published. Send JSON such as `{"model":"district","inputs":[2908,3791,3365]}` or `{"model":"60","inputs":[55]}` to POST /harvest. No login, farm identity or external provider is needed. The browser calculates locally and stores up to 30 results, including notes, on the device. Clear history on shared computers.

## Separate satellite lab

The old /predict endpoint and React client remain a synthetic-trained demonstration by default. Individual-field satellite regression still needs verified field polygons with matching harvests. The optional radar screen checks an early wet signal, later vegetation growth and a rise in ascending Sentinel-1 VH. It is an unvalidated heuristic, cannot identify rice reliably and may miss dry-seeded crops. Missing radar yields insufficient evidence. Provider HTTP retry and 15-minute worker cache apply to Open-Meteo and SoilGrids REST. Health counters reset on restart.
