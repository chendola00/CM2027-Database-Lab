import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from streamlit.testing.v1 import AppTest


PAGE = Path(__file__).resolve().parents[1] / 'pages' / '13_ducklake.py'


class DuckLakePageTests(unittest.TestCase):
    def setUp(self):
        self.storage = Mock()
        self.storage.last_successful_refresh.return_value = {'completed_at': '2026-10-20T10:00:00+00:00'}
        self.storage.query_resources.return_value = [
            {'resourceType': 'Organization', 'id': 'org-1'},
            {'resourceType': 'Practitioner', 'id': 'doc-1'},
            {'resourceType': 'Patient', 'id': 'patient-1', 'name': [{'text': 'PRIVATE_SENTINEL'}],
             'managingOrganization': {'reference': 'Organization/org-1'}},
            {'resourceType': 'Patient', 'id': 'patient-2'},
            {'resourceType': 'PractitionerRole', 'id': 'role-1',
             'practitioner': {'reference': 'Practitioner/doc-1'},
             'organization': {'reference': 'Organization/org-1'}},
        ]
        self.storage_patch = patch('db.ducklake_storage.DuckLakeStorage', return_value=self.storage)
        self.collect_patch = patch('db.fhir_mirror.collect_project_resources')
        self.storage_patch.start()
        self.collect = self.collect_patch.start()
        self.addCleanup(self.storage_patch.stop)
        self.addCleanup(self.collect_patch.stop)

    def test_load_reads_local_only_and_reports_references(self):
        app = AppTest.from_file(str(PAGE)).run()
        self.assertFalse(app.exception)
        self.collect.assert_not_called()
        self.storage.refresh_from_collection.assert_not_called()
        self.assertEqual(app.metric[0].value, '5')
        self.assertEqual(app.dataframe[2].value.iloc[0]['Organization ID'], 'org-1')
        self.assertEqual(app.dataframe[2].value.iloc[1]['Organization ID'], 'Not assigned')
        self.assertNotIn('PRIVATE_SENTINEL', str([frame.value for frame in app.dataframe]))

    def test_explicit_sync_only(self):
        app = AppTest.from_file(str(PAGE)).run()
        app.button[0].click().run()
        self.assertFalse(app.exception)
        self.collect.assert_called_once_with(count=20, max_pages=100)
        self.storage.refresh_from_collection.assert_called_once_with(self.collect.return_value)
        self.assertEqual(len(app.success), 1)

    def test_collection_failure_sanitized_and_no_refresh(self):
        self.collect.side_effect = RuntimeError('PRIVATE_SENTINEL https://secret.invalid?cursor=private')
        app = AppTest.from_file(str(PAGE)).run()
        app.button[0].click().run()
        self.assertFalse(app.exception)
        self.storage.refresh_from_collection.assert_not_called()
        self.assertFalse(app.success)
        self.assertNotIn('PRIVATE_SENTINEL', app.error[0].value)

    def test_storage_failure_sanitized(self):
        self.storage.refresh_from_collection.side_effect = RuntimeError('PRIVATE_SENTINEL')
        app = AppTest.from_file(str(PAGE)).run()
        app.button[0].click().run()
        self.assertFalse(app.exception)
        self.assertFalse(app.success)
        self.assertNotIn('PRIVATE_SENTINEL', app.error[0].value)

    def test_empty_mirror_and_unavailable_storage(self):
        self.storage.last_successful_refresh.return_value = None
        self.storage.query_resources.return_value = []
        app = AppTest.from_file(str(PAGE)).run()
        self.assertFalse(app.exception)
        self.assertEqual(app.metric[0].value, '0')
        self.storage.initialize.side_effect = RuntimeError('PRIVATE_SENTINEL')
        app.run()
        self.assertFalse(app.exception)
        self.assertNotIn('PRIVATE_SENTINEL', app.error[0].value)


if __name__ == '__main__':
    unittest.main()
