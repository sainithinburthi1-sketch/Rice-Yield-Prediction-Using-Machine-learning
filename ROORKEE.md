# Roorkee satellite yield study

[Try the live model](https://sainithinburthi1-sketch.github.io/Rice-Yield-Prediction-Using-Machine-learning/roorkee.html)

This retrospective experiment covers three villages near Roorkee in Haridwar district, Uttarakhand, in Kharif 2024. It cannot establish accuracy for Telangana, a new season or an early forecast.

## Data and attribution

Akash Kumar, [Figshare dataset, version 1](https://doi.org/10.6084/m9.figshare.33158120.v1), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Associated study by A. Kumar and S. Khare, *Field area, not canopy greenness, governs object-based crop yield models in fragmented smallholder systems: a foundation-model segmentation framework for the upper Indo-Gangetic Plain*. RiceSense matched the records, converted units, removed identifiers and produced its own fits and validation results.

The study describes replicated crop cuts with moisture correction and scaling to farmer-reported harvest totals. We divide harvest kg by declared area in hectares (632.41 square metres per local bigha). Both reporting and plot size errors affect these yields. These are survey-derived labels, without independent whole-field weighing or surveyed area verification.

## Reproduce

Download the three original CSVs outside the checkout and retain the filenames below. Keep personal details and coordinates out of source control.

- [rice_field_survey_kharif2024.csv](https://ndownloader.figshare.com/files/67251845)
- [rice_field_features.csv](https://ndownloader.figshare.com/files/67251890)
- [rice_ndvi_timeseries.csv](https://ndownloader.figshare.com/files/67251893)

From backend with the project dependencies installed, run `python -m models.roorkee /path/to/csv-folder`. The script checks the file hashes and matches 15 of 17 surveyed fields by ID, harvest mass and yield. Two have no matching satellite series. The NDVI table lacks IDs, so the script checks row alignment by reproducing all three published features to within 1e-8.

The model uses the mean, peak and population standard deviation of nine Sentinel-2 NDVI values from June 12 to October 25 after Savitzky–Golay smoothing (window 7, order 3, observation order despite irregular dates). Only these three inputs enter standardized ridge regression with alpha 10. Scaling and fitting repeat inside each training fold. The final model uses all 15 fields.

| Held out | MAE kg/ha | Training mean MAE kg/ha | RMSE kg/ha | Pooled R² |
|---|---:|---:|---:|---:|
| One field | 1205.85 | 1250.01 | 1496.33 | −0.1689 |
| One village | 1147.05 | 1274.16 | 1405.74 | −0.0317 |

Lower absolute error than the training mean coexists with poor squared error. Negative R² indicates greater squared error than predicting the overall sample mean. The small sample provides no reliable uncertainty interval or evidence of transfer. Avoid using these estimates for farm decisions.

## API

POST `/satellite/roorkee` with region `Roorkee`, season `Kharif 2024` and an observations object mapping all dates in [the model](docs/roorkee.json) to NDVI. Alternatively supply field as longitude/latitude pairs and rice_confirmed as true. The geographic box is approximate. Earth Engine extraction may differ from the published preprocessing. Missing dates and summaries outside training ranges stop prediction. No synthetic substitution occurs. Website examples show held-out predictions, while custom inputs use the full fit.
