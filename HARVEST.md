# Measured harvest models

[Forecast portal](https://sainithinburthi1-sketch.github.io/Rice-Yield-Prediction-Using-Machine-learning/) · [Experimental satellite lab](https://sainithinburthi1-sketch.github.io/Rice-Yield-Prediction-Using-Machine-learning/lab.html)

The homepage and POST /harvest use frozen Ridge models. No generated yield enters these models. Each reports kg/ha and an empirical range based on the 90th percentile of absolute calibration errors. These wide ranges have no guaranteed coverage on a new farm. Predictions are research estimates. Do not use them for lending, insurance, input purchases or harvest commitments.

## Data and evaluation

### District forecast

The district dataset derives from the Directorate of Economics & Statistics, Ministry of Agriculture & Farmers Welfare, Government of India, through UPAg and [India Data Portal](https://ckandev.indiadataportal.com/dataset/area-production-yield-apy). [Source CSV](https://ckandev.indiadataportal.com/dataset/f2bbc28c-6c7c-462b-9064-ea4c4213d466/resource/6f70d961-3a4f-4caa-b08f-f72f708791e1/download/cropwise-area-production-yield-upag.csv) under [ODC Attribution](https://opendatacommons.org/licenses/by/1-0/). The portal lists the resource revision as 12 October 2026. The extraction script pins its SHA-256, selects Telangana rice, checks for duplicate keys and verifies reported kg/ha against tonnes and hectares. Small-area observations are retained and may be noisy. The dataset includes 622 district-season observations from 2013–14 to 2024–25. Coverage grows from 9 to 32 districts. Boundary changes may affect comparability.

**Through 2026.** No verified 2025–26 district yields were available in the snapshot. The [Telangana Socio Economic Outlook 2026](https://www.telangana.gov.in/wp-content/uploads/2026/08/Socio-Economic-Outlook-2026.pdf#page=83), figures 5.9 and 5.10, gives a second advance estimate of 187.19 lakh tonnes of rice on 132.01 lakh acres of paddy. The implied statewide rice yield is roughly 3,504 kg/ha. This contextual ratio is excluded from training. The site reconstructs 2025–26 forecasts using 2022–23 to 2024–25 yields. It makes no claim of observing the 2025–26 outcome.

### District validation

For each season and year, center district yields on the median across reporting districts. Fit a standardized Ridge regression on the previous three deviations to predict the next deviation. Add a level halfway between the median of past targets and the average of the last two seasonal medians. The exported reference and linear contributions reconstruct the estimate for each season. No target-year area, production or median enters inference.

Rebuild at each year boundary with prior records only. The first 174 windows precede 2021–22. Use 128 rolling predictions in 2021–22 and 2022–23 to set a 90th percentile error radius. Evaluate on 128 later predictions, then refit on all 430 complete windows through 2024–25. These are retrospective comparisons. Candidate designs were examined on this history, so future validation on new seasons is needed. Publication delays and revisions are not simulated.

| Rolling MAE in kg/ha | 2023–24 | 2024–25 | Combined |
|---|---:|---:|---:|
| Previous model v3.1 | 373.68 | 176.01 | 274.85 |
| Season-adjusted Ridge | 265.21 | 176.32 | 220.76 |
| Last year | 271.69 | 201.98 | 236.84 |
| Three-year average | 312.17 | 183.78 | 247.97 |

The previous equation is frozen in backend/data/district_v31.json. The all-row comparison extrapolates it beyond its old interface bounds on 24 rows. On the 104 rows accepted by both interfaces MAE fell from 254.71 to 193.77 kg/ha. Overall R² rose from 0.2200 to 0.5059. The previous equation was slightly better by MAE in 2024–25 alone. See [full comparisons](backend/data/regional_metrics.json). Geographic validation excludes entire districts from training and median calculation, while still requiring three historical inputs for the forecast district.

### Rice trials

Yadav, R., Reddy, K. N., & Baidya Roy, S. (2025). [Indian rice crop site-scale experimental data from 1970 to 2020](https://doi.org/10.5281/zenodo.14915853). [Source workbooks](https://github.com/KNR8070/Indian_Rice_cropdata-/tree/de1920f2c437e94245b406b986f78f8b2a324146).

Use matching trial event and treatment headers within a growth cycle. Link mean plant height at 30, 60 or 90 days after sowing or transplanting to measured harvest grain yield. Convert q/ha, t/ha, kg/ha and g/m² to kg/ha. Exclude ambiguous units, years after 2020, heights outside 5–200 cm and yields outside 300–12,000 kg/ha. Deduplicate identical year/site/height/yield tuples per stage. These are treatment summaries, sometimes overlapping across stages, not independent farms. Some workbook units appear questionable. No unit is silently relabelled. Variety, fertilizer and irrigation coding differs by experiment and is not harmonized. Farm notes are local metadata only.

Fit before 2008, calibrate 2008–12, test 2013–20. Each row below represents a separate one-input model.

| Day | Fit / calibration / test | Test MAE kg/ha | Mean baseline | Geographic MAE |
|---|---|---:|---:|---:|
| 30 | 214 / 52 / 61 | 1911.10 | 2080.09 | 2087.38 |
| 60 | 138 / 52 / 79 | 1176.72 | 1324.73 | 1156.81 |
| 90 | 140 / 44 / 73 | 1472.97 | 1785.96 | 1472.35 |

Geographic evaluation refits across five folds grouped by site code or state/district, retaining the temporal cutoffs. District geographic MAE was 221.52 kg/ha. Site holdouts do not control for all geographic overlap. Trial test coverage was 100% for very broad ranges, district coverage was 93.0%. Coverage is not prediction accuracy. Trial performance is weak, especially at day 30. Inputs beyond the training range are rejected. Validation errors above include all held-out rows, even those beyond the interactive bounds.

## Reproduce

To rebuild only the district model from the bundled data, run `python -m models.train_regional_model` in backend. For a full rebuild, download the UPAg CSV linked above. The trainer checks the CSV hash. Use Python 3.12 from the repository root.

```bash
git clone https://github.com/KNR8070/Indian_Rice_cropdata-.git trials
git -C trials checkout de1920f2c437e94245b406b986f78f8b2a324146
pip install -r backend/requirements.txt openpyxl==3.1.5
cd backend
python -m models.harvest /path/to/upag.csv ../trials
cd ..
node --test portal_tests/test.mjs
cd backend
python -m unittest discover -s tests
```

The trainer exports coefficients, bounds and metrics into backend/data and docs. No raw experimental workbooks are published. Send JSON such as `{"model":"district","season":"Rabi","inputs":[3400,3650,3550]}` or `{"model":"60","inputs":[55]}` to POST /harvest. District season defaults to Kharif for older clients. No login, farm identity or external provider is needed. The browser calculates locally and stores up to 30 results, including notes, on the device. Clear history on shared computers.

## Separate satellite lab

The /predict endpoint supports a synthetic demo and [separate observed field reports](FIELD_DATA.md). Telangana field regression still needs matching harvests. The [Roorkee study](ROORKEE.md) has a separate endpoint for Uttarakhand. The optional radar screen checks an early wet signal, later vegetation growth and a rise in ascending Sentinel-1 VH. It is an unvalidated heuristic, cannot identify rice reliably and may miss dry-seeded crops. Missing radar yields insufficient evidence. Provider HTTP retry and 15-minute worker cache apply to Open-Meteo and SoilGrids REST. Health counters reset on restart.
