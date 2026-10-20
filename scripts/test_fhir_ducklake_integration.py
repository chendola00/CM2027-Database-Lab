"""GET-only HAPI collection followed by isolated local DuckLake verification.

Run from the repository root with the existing virtual environment. Every run
keeps a new ignored test directory; the default mirror is never refreshed.
"""

import re
import sys
import tempfile
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from db.ducklake_storage import DuckLakeStorage, DEFAULT_DIRECTORY
from db.fhir_mirror import RESOURCE_TYPES, collect_project_resources


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def verify(storage, collection, refresh):
    counts = {}
    for kind in RESOURCE_TYPES:
        expected = collection["resources"][kind]
        actual = storage.query_resources(kind)
        expected_by_id = {resource["id"]: resource for resource in expected}
        actual_by_id = {resource["id"]: resource for resource in actual}
        require(len(actual) == len(actual_by_id), "Duplicate stored resource identities.")
        require(actual_by_id == expected_by_id, "Stored identities or full JSON differ from collection.")
        counts[kind] = len(actual)
    require(counts == refresh["resource_counts"], "Refresh resource counts differ.")
    require(storage.last_successful_refresh() == refresh, "Last successful refresh metadata differs.")
    require(
        len(storage.query_resources()) == sum(counts.values()),
        "Combined stored resource count differs.",
    )
    return counts


def main():
    stage = "collection"
    try:
        collection = collect_project_resources(count=2, max_pages=100)
        require(collection["metadata"]["complete"] is True, "Collection is incomplete.")
        print("Collection: PASS")
        for kind, stats in collection["metadata"]["resource_statistics"].items():
            print(f"{kind}: count={stats['count']}, pages={stats['pages']}")

        stage = "isolated storage initialization"
        DEFAULT_DIRECTORY.mkdir(parents=True, exist_ok=True)
        directory = Path(tempfile.mkdtemp(prefix="integration-", dir=DEFAULT_DIRECTORY))
        storage = DuckLakeStorage(directory)
        storage.initialize()
        require(storage.last_successful_refresh() is None, "Test directory already has sync metadata.")

        stage = "first refresh and reconnect verification"
        first = storage.refresh_from_collection(collection)
        # Storage methods close their connections; use a new object to reopen.
        reopened = DuckLakeStorage(directory)
        first_counts = verify(reopened, collection, first)
        print("First refresh, reconnect, JSON and sync metadata: PASS")

        stage = "second refresh and reconnect verification"
        second = reopened.refresh_from_collection(collection)
        reopened = DuckLakeStorage(directory)
        second_counts = verify(reopened, collection, second)
        require(first_counts == second_counts, "Logical counts changed on repeated refresh.")
        require(first["sync_run_id"] != second["sync_run_id"], "Sync run IDs are not unique.")
        print("Repeated refresh logical idempotence and sync metadata: PASS")

        stage = "DuckLake artifacts"
        require(reopened.catalog.is_file(), "DuckLake metadata catalog is missing.")
        parquet = sorted(reopened.data_directory.rglob("*.parquet"))
        require(bool(parquet), "DuckLake managed Parquet files are missing.")
        print("Metadata catalog:", reopened.catalog.relative_to(ROOT))
        print("Managed data directory:", reopened.data_directory.relative_to(ROOT))
        print("Managed Parquet file count:", len(parquet))
        print("Integration: PASS")
        return 0
    except Exception as error:
        # Never print exception traces, SQL excerpts, resource bodies, or URLs.
        # Known collector/validation errors are data-free; report only their
        # first line. DuckDB errors can contain SQL values, so strip excerpts.
        message = str(error).splitlines()[0] if str(error) else "No error message."
        message = message.replace(str(ROOT), "<repository>")
        message = re.sub(r"https?://\S+", "<URL redacted>", message)
        message = re.sub(r"(['\"]).*?\1", "<quoted value redacted>", message)
        print(f"Integration: FAIL at {stage}")
        print(f"Sanitized error: {type(error).__name__}: {message}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
