"""Local DuckLake mirror. No network collection or FHIR writes.

Single-process use: callers must serialize refreshes. Completed collection
metadata is an input contract, not cryptographic proof of server completeness.
The extension must already be installed; this module never downloads it.
"""

import json
import re
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

import duckdb

from db.fhir_connection import FHIR_BASE_URL
from db.fhir_mirror import RESOURCE_TYPES
from db.fhir_project import PROJECT_TAG_SYSTEM, PROJECT_TAG_CODE, has_project_tag


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DIRECTORY = ROOT / ".local" / "ducklake"


def _literal(value):
    return "'" + str(value).replace("'", "''") + "'"


def _timestamp(value):
    if not isinstance(value, str):
        raise ValueError("Collection timestamps must be timezone-aware ISO strings.")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        raise ValueError("Invalid collection timestamp.") from None
    if parsed.tzinfo is None:
        raise ValueError("Collection timestamp requires a timezone.")
    return parsed


def _validate_collection(collection):
    if not isinstance(collection, dict):
        raise ValueError("A completed collection is required.")
    metadata, resources = collection.get("metadata"), collection.get("resources")
    if not isinstance(metadata, dict) or not isinstance(resources, dict):
        raise ValueError("Invalid collection structure.")
    if (
        metadata.get("complete") is not True
        or metadata.get("source_base_url") != FHIR_BASE_URL.rstrip('/')
        or metadata.get("project_system") != PROJECT_TAG_SYSTEM
        or metadata.get("project_code") != PROJECT_TAG_CODE
        or set(resources) != set(RESOURCE_TYPES)
    ):
        raise ValueError("Collection is incomplete or has the wrong source/project scope.")
    if _timestamp(metadata.get("started_at")) > _timestamp(metadata.get("completed_at")):
        raise ValueError("Collection timestamps are out of order.")
    statistics = metadata.get("resource_statistics")
    if not isinstance(statistics, dict) or set(statistics) != set(RESOURCE_TYPES):
        raise ValueError("Complete resource statistics are required.")
    rows, counts = [], {}
    for kind in RESOURCE_TYPES:
        items, stats = resources[kind], statistics[kind]
        if not isinstance(items, list) or not isinstance(stats, dict):
            raise ValueError("Invalid resource collection or statistics.")
        count, pages, total = stats.get("count"), stats.get("pages"), stats.get("advertised_total")
        if (
            type(count) is not int or count != len(items)
            or type(pages) is not int or pages < 1
            or (total is not None and (type(total) is not int or total != count))
        ):
            raise ValueError("Collection counts or completeness statistics are inconsistent.")
        seen = set()
        for resource in items:
            if not isinstance(resource, dict):
                raise ValueError("Invalid resource object.")
            resource_id = resource.get("id")
            if (
                resource.get("resourceType") != kind
                or not isinstance(resource_id, str)
                or not re.fullmatch(r"[A-Za-z0-9.-]{1,64}", resource_id)
                or not has_project_tag(resource)
                or resource_id in seen
            ):
                raise ValueError("Invalid, foreign-tagged, or duplicate resource identity.")
            seen.add(resource_id)
            meta = resource["meta"]
            version, updated = meta.get("versionId"), meta.get("lastUpdated")
            if version is not None and (not isinstance(version, str) or not re.fullmatch(r"[A-Za-z0-9.-]{1,64}", version)):
                raise ValueError("Invalid resource version ID.")
            if updated is not None:
                _timestamp(updated)
            try:
                payload = json.dumps(resource, ensure_ascii=False, allow_nan=False)
            except (ValueError, TypeError):
                raise ValueError("Resource is not valid JSON.") from None
            rows.append((kind, resource_id, version, updated, payload))
        counts[kind] = count
    return rows, counts, metadata


class DuckLakeStorage:
    def __init__(self, directory=DEFAULT_DIRECTORY):
        self.directory = Path(directory).resolve()
        self.catalog = self.directory / "metadata.ducklake"
        self.data_directory = self.directory / "data"

    def _connect(self):
        self.data_directory.mkdir(parents=True, exist_ok=True)
        connection = duckdb.connect(":memory:")
        try:
            # Reuse the extension cache established by the standalone proof.
            cache = ROOT / ".local" / "ducklake_poc" / "extensions"
            if cache.exists():
                connection.execute(f"SET extension_directory = {_literal(cache)}")
            connection.execute("SET autoinstall_known_extensions = false")
            connection.execute("LOAD ducklake")
            connection.execute(
                f"ATTACH {_literal('ducklake:' + str(self.catalog))} AS mirror "
                f"(DATA_PATH {_literal(self.data_directory)}, DATA_INLINING_ROW_LIMIT 0)"
            )
            return connection
        except Exception:
            connection.close()
            raise

    def initialize(self):
        with self._connect() as connection:
            connection.execute(
                "CREATE TABLE IF NOT EXISTS mirror.main.fhir_resources ("
                "resource_type VARCHAR, resource_id VARCHAR, version_id VARCHAR, "
                "last_updated VARCHAR, resource_json VARCHAR, source_base_url VARCHAR, "
                "project_system VARCHAR, project_code VARCHAR, mirrored_at VARCHAR, sync_run_id VARCHAR)"
            )
            connection.execute(
                "CREATE TABLE IF NOT EXISTS mirror.main.sync_runs ("
                "sync_run_id VARCHAR, completed_at VARCHAR, collection_started_at VARCHAR, "
                "collection_completed_at VARCHAR, source_base_url VARCHAR, "
                "project_system VARCHAR, project_code VARCHAR, resource_counts VARCHAR)"
            )

    def _insert_resources(self, connection, rows):
        if rows:
            connection.executemany(
                "INSERT INTO mirror.main.fhir_resources VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", rows
            )

    def refresh_from_collection(self, collection):
        rows, counts, metadata = _validate_collection(collection)
        run_id = str(uuid4())
        mirrored_at = datetime.now(timezone.utc).isoformat()
        source = FHIR_BASE_URL.rstrip('/')
        stored_rows = [row + (source, PROJECT_TAG_SYSTEM, PROJECT_TAG_CODE, mirrored_at, run_id) for row in rows]
        self.initialize()
        with self._connect() as connection:
            connection.execute("BEGIN TRANSACTION")
            try:
                connection.execute("DELETE FROM mirror.main.fhir_resources")
                self._insert_resources(connection, stored_rows)
                connection.execute(
                    "INSERT INTO mirror.main.sync_runs VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                    [run_id, mirrored_at, metadata["started_at"], metadata["completed_at"],
                     source, PROJECT_TAG_SYSTEM, PROJECT_TAG_CODE, json.dumps(counts)],
                )
                connection.execute("COMMIT")
            except Exception:
                connection.execute("ROLLBACK")
                raise
        return {"sync_run_id": run_id, "completed_at": mirrored_at, "resource_counts": counts}

    def query_resources(self, resource_type=None):
        """Read full JSON resources, optionally restricted to one resource type."""
        if resource_type is not None and resource_type not in RESOURCE_TYPES:
            raise ValueError("Unsupported resource type.")
        with self._connect() as connection:
            sql = "SELECT resource_json FROM mirror.main.fhir_resources"
            params = []
            if resource_type is not None:
                sql += " WHERE resource_type = ?"
                params.append(resource_type)
            rows = connection.execute(sql + " ORDER BY resource_type, resource_id", params).fetchall()
        return [json.loads(row[0]) for row in rows]

    def last_successful_refresh(self):
        with self._connect() as connection:
            row = connection.execute(
                "SELECT sync_run_id, completed_at, resource_counts FROM mirror.main.sync_runs "
                "ORDER BY completed_at DESC, sync_run_id DESC LIMIT 1"
            ).fetchone()
        return None if row is None else {
            "sync_run_id": row[0], "completed_at": row[1], "resource_counts": json.loads(row[2])
        }
