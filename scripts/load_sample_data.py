"""
Load SEI sample CSVs into DuckDB.
Run from the dbt project root directory.

Usage:
    python scripts/load_sample_data.py
"""

import duckdb
import os

DB_PATH = os.environ.get("DUCKDB_PATH", "dbt_sei_to_advent.duckdb")
DATA_DIR = os.path.join(os.path.dirname(__file__), "..", "sample_data")

con = duckdb.connect(DB_PATH)
con.execute("CREATE SCHEMA IF NOT EXISTS raw_sei")

tables = {
    "securities": "sei_securities.csv",
    "asset_classes": "sei_asset_classes.csv",
    "security_classifications": "sei_security_classifications.csv",
}

for table_name, csv_file in tables.items():
    csv_path = os.path.join(DATA_DIR, csv_file)
    con.execute(f"CREATE OR REPLACE TABLE raw_sei.{table_name} AS SELECT * FROM read_csv_auto('{csv_path}')")
    count = con.execute(f"SELECT COUNT(*) FROM raw_sei.{table_name}").fetchone()[0]
    print(f"  raw_sei.{table_name}: {count} rows loaded")

con.close()
print(f"\nDone. Database: {DB_PATH}")
