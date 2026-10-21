import tempfile
import io
import json
from contextlib import redirect_stdout, redirect_stderr
import unittest
from copy import deepcopy
from pathlib import Path
from unittest.mock import patch

from db.ducklake_storage import DuckLakeStorage, DEFAULT_DIRECTORY
from db.fhir_connection import FHIR_BASE_URL
from db.fhir_mirror import RESOURCE_TYPES, project_document, SCHEMA_VERSION, DOCUMENT_PROJECTION_VERSION
from db.fhir_project import PROJECT_TAG_SYSTEM, PROJECT_TAG_CODE


def collection():
    resources = {
        kind: [{"resourceType": kind, "id": "synthetic-1", "active": True,
                "meta": {"versionId": "1", "lastUpdated": "2026-10-20T10:00:00Z",
                         "tag": [{"system": PROJECT_TAG_SYSTEM, "code": PROJECT_TAG_CODE}]},
                "extension": [{"url": "urn:synthetic:test", "valueString": "Å synthetic"}]}]
        for kind in RESOURCE_TYPES
    }
    resources['DocumentReference'][0].update({
        'status': 'current', 'date': '2026-10-20T10:00:00Z',
        'subject': {'reference': 'Patient/synthetic-1'}, 'author': [{'reference': 'Practitioner/synthetic-1'}],
        'content': [{'attachment': {'title': 'synthetic.pdf', 'contentType': 'application/pdf', 'size': 12,
                                   'data': 'PRIVATE_BASE64_SENTINEL'}}],
        'text': {'div': 'PRIVATE_NARRATIVE_SENTINEL'},
    })
    return {"resources": resources, "metadata": {
        "schema_version": SCHEMA_VERSION, "document_projection_version": DOCUMENT_PROJECTION_VERSION,
        "collected_resource_types": list(RESOURCE_TYPES), "complete": True, "source_base_url": FHIR_BASE_URL.rstrip('/'),
        "project_system": PROJECT_TAG_SYSTEM, "project_code": PROJECT_TAG_CODE,
        "started_at": "2026-10-20T10:00:00Z", "completed_at": "2026-10-20T10:01:00Z",
        "resource_statistics": {kind: {"count": 1, "pages": 1, "advertised_total": 1} for kind in RESOURCE_TYPES},
    }}


class StorageTests(unittest.TestCase):
    def setUp(self):
        # Isolated temporary catalog only; never open the default mirror.
        # Preserve test artifacts for inspection; never remove existing data.
        self.directory = Path(tempfile.mkdtemp(prefix="kth-ducklake-storage-test-"))
        self.storage = DuckLakeStorage(self.directory)
        self.sample = collection()

    def test_first_refresh_json_and_reconnect(self):
        self.storage.initialize()
        self.assertIsNone(self.storage.last_successful_refresh())
        result = self.storage.refresh_from_collection(self.sample)
        reopened = DuckLakeStorage(self.directory)
        for kind in RESOURCE_TYPES:
            expected = self.sample['resources'][kind]
            if kind == 'DocumentReference': expected = [project_document(item) for item in expected]
            self.assertEqual(reopened.query_resources(kind), expected)
        self.assertEqual(reopened.last_successful_refresh(), result)
        self.assertTrue(self.storage.catalog.is_file())
        self.assertTrue(list(self.storage.data_directory.rglob('*.parquet')))

    def test_repeated_refresh_and_removal(self):
        first = self.storage.refresh_from_collection(self.sample)
        second = self.storage.refresh_from_collection(self.sample)
        self.assertNotEqual(first['sync_run_id'], second['sync_run_id'])
        self.assertEqual(len(self.storage.query_resources()), 8)
        self.sample['resources']['Patient'] = []
        self.sample['metadata']['resource_statistics']['Patient'].update(count=0, advertised_total=0)
        self.storage.refresh_from_collection(self.sample)
        self.assertEqual(self.storage.query_resources('Patient'), [])
        self.assertEqual(len(self.storage.query_resources()), 7)

    def test_invalid_collections_preserve_previous_mirror(self):
        prior = self.storage.refresh_from_collection(self.sample)
        cases = []
        bad = deepcopy(self.sample); bad['metadata']['complete'] = False; cases.append(bad)
        bad = deepcopy(self.sample); bad['metadata']['source_base_url'] = 'https://other.invalid'; cases.append(bad)
        bad = deepcopy(self.sample); bad['resources']['Patient'][0]['meta']['tag'] = []; cases.append(bad)
        bad = deepcopy(self.sample); bad['resources']['Patient'][0]['id'] = 'bad/id'; cases.append(bad)
        bad = deepcopy(self.sample); bad['resources']['Patient'][0]['resourceType'] = 'Organization'; cases.append(bad)
        bad = deepcopy(self.sample); bad['metadata']['resource_statistics']['Patient']['count'] = 9; cases.append(bad)
        for conflicting in (False, True):
            bad = deepcopy(self.sample)
            duplicate = deepcopy(bad['resources']['Patient'][0])
            if conflicting: duplicate['meta']['versionId'] = '2'
            bad['resources']['Patient'].append(duplicate)
            bad['metadata']['resource_statistics']['Patient'].update(count=2, advertised_total=2)
            cases.append(bad)
        for bad in cases:
            with self.assertRaises(ValueError):
                self.storage.refresh_from_collection(bad)
            self.assertEqual(self.storage.last_successful_refresh(), prior)
            self.assertEqual(len(self.storage.query_resources()), 8)

    def test_real_ducklake_transaction_rollback_after_partial_insert(self):
        prior = self.storage.refresh_from_collection(self.sample)
        before = self.storage.query_resources()
        original = self.storage._insert_resources
        def fail_after_insert(connection, rows):
            original(connection, rows[:1])
            # Execute an actual failing SQL statement inside the transaction.
            connection.execute('INSERT INTO mirror.main.table_that_does_not_exist VALUES (1)')
        with patch.object(self.storage, '_insert_resources', side_effect=fail_after_insert):
            with self.assertRaises(Exception):
                self.storage.refresh_from_collection(self.sample)
        reopened = DuckLakeStorage(self.directory)
        self.assertEqual(reopened.query_resources(), before)
        self.assertEqual(reopened.last_successful_refresh(), prior)

    def test_document_allowlist_in_storage_parquet_and_logs(self):
        document = self.sample['resources']['DocumentReference'][0]
        document['content'][0]['attachment']['data'] = 'PRIVATE_BASE64_SENTINEL'
        document['extension'] = [{'url': 'urn:private', 'valueString': 'PRIVATE_BYTES_SENTINEL'}]
        document['unexpected'] = {'data': 'PRIVATE_OTHER_SENTINEL'}
        log = io.StringIO()
        with redirect_stdout(log), redirect_stderr(log):
            self.storage.refresh_from_collection(self.sample)
            result = self.storage.query_resources('DocumentReference')[0]
        self.assertEqual(result, project_document(document))
        self.assertEqual(set(result), {'resourceType', 'id', 'meta', '_mirror_projection',
                                      'status', 'date', 'subject', 'author', 'content'})
        self.assertEqual(set(result['content'][0]['attachment']), {'title', 'contentType', 'size'})
        with self.storage._connect() as connection:
            stored = connection.execute("SELECT resource_json FROM mirror.main.fhir_resources WHERE resource_type='DocumentReference'").fetchone()[0]
            history = str(connection.execute('SELECT * FROM mirror.main.sync_runs').fetchall())
            files = list(self.storage.data_directory.rglob('*.parquet'))
            # Query physical files as well as the logical table, including snapshots.
            physical = str(connection.execute('SELECT * FROM read_parquet(?)', [[str(p) for p in files if p.parent.name == 'fhir_resources']]).fetchall())
        for sentinel in ('PRIVATE_BASE64_SENTINEL', 'PRIVATE_BYTES_SENTINEL', 'PRIVATE_NARRATIVE_SENTINEL', 'PRIVATE_OTHER_SENTINEL'):
            self.assertNotIn(sentinel, stored + history + physical + log.getvalue())
        self.assertNotIn('data', json.loads(stored)['content'][0]['attachment'])

    def test_legacy_history_and_rows_survive_initialize(self):
        # Build the exact old two-table schema in this isolated catalog.
        with self.storage._connect() as connection:
            connection.execute('CREATE TABLE mirror.main.fhir_resources (resource_type VARCHAR, resource_id VARCHAR, version_id VARCHAR, last_updated VARCHAR, resource_json VARCHAR, source_base_url VARCHAR, project_system VARCHAR, project_code VARCHAR, mirrored_at VARCHAR, sync_run_id VARCHAR)')
            connection.execute('CREATE TABLE mirror.main.sync_runs (sync_run_id VARCHAR, completed_at VARCHAR, collection_started_at VARCHAR, collection_completed_at VARCHAR, source_base_url VARCHAR, project_system VARCHAR, project_code VARCHAR, resource_counts VARCHAR)')
            counts = {kind: 1 for kind in RESOURCE_TYPES[:4]}
            for kind in RESOURCE_TYPES[:4]:
                resource = self.sample['resources'][kind][0]
                connection.execute('INSERT INTO mirror.main.fhir_resources VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)',
                    [kind, resource['id'], '1', None, json.dumps(resource), FHIR_BASE_URL.rstrip('/'), PROJECT_TAG_SYSTEM, PROJECT_TAG_CODE, '2026-10-20T10:00:00Z', 'legacy-run'])
            connection.execute('INSERT INTO mirror.main.sync_runs VALUES (?, ?, ?, ?, ?, ?, ?, ?)',
                ['legacy-run', '2026-10-20T10:00:00Z', '2026-10-20T09:00:00Z', '2026-10-20T10:00:00Z', FHIR_BASE_URL.rstrip('/'), PROJECT_TAG_SYSTEM, PROJECT_TAG_CODE, json.dumps(counts)])
        previous = self.storage.query_resources()
        legacy = self.storage.last_successful_refresh()
        self.assertEqual(legacy['schema_version'], 1)
        self.assertEqual(set(legacy['collected_resource_types']), set(RESOURCE_TYPES[:4]))
        self.storage.initialize()
        self.assertEqual(self.storage.query_resources(), previous)
        self.assertEqual(self.storage.last_successful_refresh(), legacy)
        latest = self.storage.refresh_from_collection(self.sample)
        self.assertEqual(latest['schema_version'], 2)
        history = self.storage.sync_history()
        self.assertEqual(len(history), 2)
        self.assertEqual(history[1], legacy)
        self.assertEqual(history[0]['collected_resource_types'], list(RESOURCE_TYPES))

    def test_missing_group_or_contract_and_invalid_document_preserve_snapshot(self):
        prior = self.storage.refresh_from_collection(self.sample)
        cases = []
        bad = deepcopy(self.sample); del bad['resources']['Appointment']; cases.append(bad)
        bad = deepcopy(self.sample); del bad['metadata']['schema_version']; cases.append(bad)
        bad = deepcopy(self.sample); bad['resources']['DocumentReference'][0]['subject']['reference'] = 'Patient/bad/id'; cases.append(bad)
        bad = deepcopy(self.sample); bad['resources']['DocumentReference'][0]['content'] = []; cases.append(bad)
        for bad in cases:
            with self.assertRaises(ValueError): self.storage.refresh_from_collection(bad)
            self.assertEqual(self.storage.last_successful_refresh(), prior)
            self.assertEqual(len(self.storage.query_resources()), 8)

    def test_failure_after_sync_metadata_insert_rolls_back_all_tables(self):
        prior = self.storage.refresh_from_collection(self.sample)
        before = self.storage.query_resources()
        # A deliberately incompatible contract table forces failure AFTER the
        # resources and sync_runs insert, proving cross-table rollback.
        with self.storage._connect() as connection:
            connection.execute('ALTER TABLE mirror.main.sync_contracts ADD COLUMN required_marker INTEGER')
        with self.assertRaises(Exception): self.storage.refresh_from_collection(self.sample)
        self.assertEqual(self.storage.query_resources(), before)
        self.assertEqual(self.storage.last_successful_refresh(), prior)
        self.assertEqual(len(self.storage.sync_history()), 1)


if __name__ == '__main__':
    unittest.main()
