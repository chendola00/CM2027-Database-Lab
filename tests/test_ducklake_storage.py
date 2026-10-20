import tempfile
import unittest
from copy import deepcopy
from pathlib import Path
from unittest.mock import patch

from db.ducklake_storage import DuckLakeStorage, DEFAULT_DIRECTORY
from db.fhir_connection import FHIR_BASE_URL
from db.fhir_mirror import RESOURCE_TYPES
from db.fhir_project import PROJECT_TAG_SYSTEM, PROJECT_TAG_CODE


def collection():
    resources = {
        kind: [{"resourceType": kind, "id": "synthetic-1", "active": True,
                "meta": {"versionId": "1", "lastUpdated": "2026-10-20T10:00:00Z",
                         "tag": [{"system": PROJECT_TAG_SYSTEM, "code": PROJECT_TAG_CODE}]},
                "extension": [{"url": "urn:synthetic:test", "valueString": "Å synthetic"}]}]
        for kind in RESOURCE_TYPES
    }
    return {"resources": resources, "metadata": {
        "complete": True, "source_base_url": FHIR_BASE_URL.rstrip('/'),
        "project_system": PROJECT_TAG_SYSTEM, "project_code": PROJECT_TAG_CODE,
        "started_at": "2026-10-20T10:00:00Z", "completed_at": "2026-10-20T10:01:00Z",
        "resource_statistics": {kind: {"count": 1, "pages": 1, "advertised_total": 1} for kind in RESOURCE_TYPES},
    }}


class StorageTests(unittest.TestCase):
    def setUp(self):
        DEFAULT_DIRECTORY.mkdir(parents=True, exist_ok=True)
        # Preserve test artifacts for inspection; never remove existing data.
        self.directory = Path(tempfile.mkdtemp(prefix="test-", dir=DEFAULT_DIRECTORY))
        self.storage = DuckLakeStorage(self.directory)
        self.sample = collection()

    def test_first_refresh_json_and_reconnect(self):
        self.storage.initialize()
        self.assertIsNone(self.storage.last_successful_refresh())
        result = self.storage.refresh_from_collection(self.sample)
        reopened = DuckLakeStorage(self.directory)
        for kind in RESOURCE_TYPES:
            self.assertEqual(reopened.query_resources(kind), self.sample['resources'][kind])
        self.assertEqual(reopened.last_successful_refresh(), result)
        self.assertTrue(self.storage.catalog.is_file())
        self.assertTrue(list(self.storage.data_directory.rglob('*.parquet')))

    def test_repeated_refresh_and_removal(self):
        first = self.storage.refresh_from_collection(self.sample)
        second = self.storage.refresh_from_collection(self.sample)
        self.assertNotEqual(first['sync_run_id'], second['sync_run_id'])
        self.assertEqual(len(self.storage.query_resources()), 4)
        self.sample['resources']['Patient'] = []
        self.sample['metadata']['resource_statistics']['Patient'].update(count=0, advertised_total=0)
        self.storage.refresh_from_collection(self.sample)
        self.assertEqual(self.storage.query_resources('Patient'), [])
        self.assertEqual(len(self.storage.query_resources()), 3)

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
            self.assertEqual(len(self.storage.query_resources()), 4)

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


if __name__ == '__main__':
    unittest.main()
