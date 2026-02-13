# SEI to Advent Advantage - dbt Transformation Project

## Quick Start

```bash
# 1. Install
pip install dbt-duckdb duckdb

# 2. Setup profile
copy profiles.yml %USERPROFILE%\.dbt\profiles.yml

# 3. Place dbt-utils in dbt_packages/dbt_utils/ (clone or copy manually)

# 4. Load sample data into DuckDB
python scripts/load_sample_data.py

# 5. Run the pipeline
dbt seed
dbt run
dbt test

# 6. Query results
duckdb dbt_sei_to_advent.duckdb -c "SELECT * FROM main_marts.advent_securities LIMIT 10"
```

## Project Structure

```
dbt_sei_to_advent/
├── dbt_project.yml
├── profiles.yml
├── packages.yml
├── models/
│   ├── sources/
│   │   └── sei_sources.yml
│   ├── staging/
│   │   ├── stg_sei_securities.sql
│   │   ├── stg_sei_asset_class.sql
│   │   └── stg_staging.yml
│   ├── mappings/
│   │   ├── map_sei_to_advent_asset_class.sql   (Level 1)
│   │   ├── map_sei_to_advent_strategy.sql      (Level 2)
│   │   └── map_mappings.yml
│   └── marts/
│       ├── advent_securities.sql
│       └── mart_advent.yml
├── seeds/
│   ├── seed_asset_class_crosswalk.csv          (26 mappings)
│   └── seed_strategy_crosswalk.csv             (50 mappings)
├── sample_data/
│   ├── sei_securities.csv                      (50 securities)
│   ├── sei_asset_classes.csv                   (28 classes)
│   └── sei_security_classifications.csv
├── scripts/
│   ├── load_sample_data.py
│   └── run_tests.py
└── reports/                                    (generated)
```

## Test Automation

```bash
python scripts/run_tests.py
```

Opens `reports/test_report_latest.html` with full results.
