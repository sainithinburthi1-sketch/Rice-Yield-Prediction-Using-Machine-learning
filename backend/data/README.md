# Data provenance and limitations

## Public measured-yield benchmark

`punjab_district_yield.csv` contains 426 aligned district-year records (19 district names,
2000–2024). The yield column is reported agricultural yield, not simulated or a
plot-level measurement. It is joined with seasonal environmental features.

Source extraction: [FLagbusted/punjab-rice-yield, commit 2e4b50b](https://github.com/FLagbusted/punjab-rice-yield/tree/2e4b50b034834d49757c808ccdb2c22ad467022f).
The upstream [data documentation](https://github.com/FLagbusted/punjab-rice-yield/blob/2e4b50b034834d49757c808ccdb2c22ad467022f/data/README.md)
attributes the yield records to Directorate of Economics and Statistics (DES),
Government of India, the weather features to MERRA-2, and NDVI/EVI to MODIS via Earth Engine.
See [official DES APY portal](https://data.desagri.gov.in/website/apy-query-report-web)
and [ICAR-IIRR rice productivity database](https://icar-iirr.org/index.php/en/services/databases?id=214).
Upstream repository is MIT licensed; attribution and license included in
`UPSTREAM_LICENSE.txt`. Original upstream extraction and corrections have not been
independently audited against every official record.

Join normalized district names (lowercase, collapsed whitespace) and year. Use June–October
NDVI and EVI only if all five months are present, combine with Kharif temperature, rainfall,
humidity, rainy days and heat-day count. Drop missing matches or nonpositive/implausible yield.
No area or production used as predictors, to avoid target leakage. The three upstream inputs
can be reconstructed with `python -m models.prepare_regional_data` (requires internet).
Run `python -m models.train_regional_model` to reproduce the reported benchmark.

Regional results are NOT a substitute for field-level validation: MODIS district averages,
MERRA-2 weather and reported district yields do not correspond to the 18-feature Sentinel-2
field model. Model selection, calibration and test partitions use non-overlapping years.

## Real field harvest training

Actual field observations must be collected from consented farmer records, trials or
documented field surveys: coordinates, a verified field polygon, planting/harvest dates,
harvest year, and cleaned grain yield in kg/ha. Avoid committing private coordinates or identifiers.
See [open IIT Delhi site-scale experimental dataset](https://zenodo.org/records/14915853)
as a candidate source; its metadata and feature alignment must be checked before any use.

The field ingestion script rejects unavailable or simulated data rather than inventing features.
District-level APY records cannot be assigned to arbitrary individual points as if measured there.
