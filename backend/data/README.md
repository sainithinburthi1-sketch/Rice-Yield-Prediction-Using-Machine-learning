# Data provenance and limitations

## Telangana measured district yields

Derived from DES via UPAg and [India Data Portal](https://ckandev.indiadataportal.com/dataset/area-production-yield-apy) under [ODC-BY](https://opendatacommons.org/licenses/by/1-0/). Latest reported year in this snapshot is 2024–25.

See [source, limitations and splits](../../HARVEST.md). Use `python -m models.prepare_regional_data /path/to/upag.csv` from backend to regenerate telangana_district_yield.csv and its public copy. The CSV uses the start year of the agricultural season. Run `python -m models.train_regional_model` to regenerate coefficients and the benchmark.

## Real field harvest training

Follow the current [field record contract](../../FIELD_DATA.md) before ingestion.

Actual field observations must be collected from consented farmer records, trials or
documented field surveys: coordinates, a verified field polygon, planting/harvest dates,
harvest year, and cleaned grain yield in kg/ha. Avoid committing private coordinates or identifiers.
See [open IIT Delhi site-scale experimental dataset](https://zenodo.org/records/14915853)
as a candidate source; its metadata and feature alignment must be checked before any use.

The field ingestion script rejects unavailable or simulated data rather than inventing features.
District-level APY records cannot be assigned to arbitrary individual points as if measured there.
