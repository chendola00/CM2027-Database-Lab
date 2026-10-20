"""Prove local DuckLake persistence with synthetic data; never contact HAPI.

Run: .venv/bin/python -B scripts/ducklake_persistence_poc.py
First run downloads the official DuckLake extension. Each run keeps its own
catalog and managed data directory; previous files are never removed.
"""

import json
from pathlib import Path
import tempfile

import duckdb


ROOT = Path(__file__).resolve().parents[1]
LOCAL_DIR = ROOT / ".local" / "ducklake_poc"


def sql_string(value):
    return "'" + str(value).replace("'", "''") + "'"


def connect_lake(catalog, data_dir, extension_dir):
    connection = duckdb.connect(":memory:")
    try:
        connection.execute(f"SET extension_directory = {sql_string(extension_dir)}")
        connection.execute("INSTALL ducklake")
        connection.execute("LOAD ducklake")
        # Disable inlining so even this one-row fixture produces managed Parquet.
        connection.execute(
            f"ATTACH {sql_string('ducklake:' + str(catalog))} AS poc "
            f"(DATA_PATH {sql_string(data_dir)}, DATA_INLINING_ROW_LIMIT 0)"
        )
        return connection
    except Exception:
        connection.close()
        raise


def main():
    LOCAL_DIR.mkdir(parents=True, exist_ok=True)
    extension_dir = LOCAL_DIR / "extensions"
    extension_dir.mkdir(exist_ok=True)
    run_dir = Path(tempfile.mkdtemp(prefix="run-", dir=LOCAL_DIR))
    catalog = run_dir / "metadata.ducklake"
    data_dir = run_dir / "data"
    data_dir.mkdir()
    fixture = {
        "resourceType": "Organization",
        "id": "synthetic-local-poc",
        "active": True,
        "name": "SYNTHETIC Local DuckLake Organization",
    }

    connection = connect_lake(catalog, data_dir, extension_dir)
    try:
        extension_version = connection.execute(
            "SELECT extension_version FROM duckdb_extensions() "
            "WHERE extension_name = 'ducklake' AND loaded"
        ).fetchone()[0]
        connection.execute(
            "CREATE TABLE poc.main.fhir_organizations "
            "(resource_id VARCHAR, resource_json VARCHAR)"
        )
        connection.execute(
            "INSERT INTO poc.main.fhir_organizations VALUES (?, ?)",
            [fixture["id"], json.dumps(fixture)],
        )
    finally:
        connection.close()

    # A fresh connection must read through the DuckLake catalog after close.
    connection = connect_lake(catalog, data_dir, extension_dir)
    try:
        rows = connection.execute(
            "SELECT resource_id, resource_json FROM poc.main.fhir_organizations"
        ).fetchall()
        if len(rows) != 1 or rows[0][0] != fixture["id"] or json.loads(rows[0][1]) != fixture:
            raise AssertionError("Reopened DuckLake did not preserve the fixture.")
        snapshots = connection.execute("SELECT count(*) FROM poc.snapshots()").fetchone()[0]
    finally:
        connection.close()

    parquet_files = sorted(data_dir.rglob("*.parquet"))
    if not catalog.is_file() or not parquet_files:
        raise AssertionError("Expected a DuckLake metadata catalog and managed Parquet.")
    print(f"DuckDB version: {duckdb.__version__}")
    print(f"DuckLake extension version: {extension_version}")
    print("Persistence PASS: reopened connection returned one identical Organization.")
    print(f"DuckLake snapshots: {snapshots}")
    print(f"Metadata catalog: {catalog}")
    print(f"Managed data directory: {data_dir}")
    for path in parquet_files:
        print(f"Managed Parquet: {path}")
    print(f"Local extension directory: {extension_dir}")
    print("No HAPI requests. No existing files deleted.")


if __name__ == "__main__":
    main()
