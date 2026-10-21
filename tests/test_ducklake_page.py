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

    def eight_resources(self):
        original = self.storage.query_resources.return_value[:]
        original.extend([
            {'resourceType': 'Appointment', 'id': 'appointment-1', 'status': 'booked',
             'participant': [{'actor': {'reference': 'Patient/patient-1'}},
                             {'actor': {'reference': 'Practitioner/missing'}}]},
            {'resourceType': 'Observation', 'id': 'observation-1', 'status': 'amended',
             'code': {'coding': [{'system': 'http://loinc.org', 'code': '8867-4'}]},
             'subject': {'reference': 'Patient/patient-1'}, 'performer': [{'reference': 'Practitioner/doc-1'}],
             'valueQuantity': {'value': 75, 'code': '/min', 'system': 'http://unitsofmeasure.org'}},
            {'resourceType': 'Condition', 'id': 'condition-1',
             'code': {'coding': [{'system': 'http://hl7.org/fhir/sid/icd-10', 'code': 'I10'}]},
             'clinicalStatus': {'coding': [{'system': 'http://terminology.hl7.org/CodeSystem/condition-clinical', 'code': 'resolved'}]},
             'subject': {'reference': 'Patient/patient-1'}, 'recorder': {'reference': 'Practitioner/doc-1'}},
            {'resourceType': 'DocumentReference', 'id': 'document-1', '_mirror_projection': 'document-metadata-v1',
             'subject': {'reference': 'Patient/patient-1'}, 'author': [{'reference': 'Practitioner/doc-1'}],
             'context': {'related': [{'reference': 'Observation/observation-1'}]},
             'content': [{'attachment': {'contentType': 'application/pdf', 'size': 679}}]},
        ])
        self.storage.query_resources.return_value = original
        self.storage.last_successful_refresh.return_value = {
            'completed_at': '2026-10-21T10:00:00Z', 'schema_version': 2,
            'collected_resource_types': ['Organization', 'Patient', 'Practitioner', 'PractitionerRole',
                                         'Appointment', 'Observation', 'Condition', 'DocumentReference'],
        }

    def table(self, app, column):
        return next(frame.value for frame in app.dataframe if column in frame.value.columns)

    def test_legacy_scope_is_explicit(self):
        app = AppTest.from_file(str(PAGE)).run()
        self.assertFalse(app.exception)
        self.assertTrue(any('Legacy four-type sync' in item.value for item in app.info))
        summary = self.table(app, 'Resource type')
        self.assertEqual(len(summary), 8)
        self.assertEqual(summary[summary['Resource type'] == 'Appointment'].iloc[0]['Count'], 0)
        self.collect.assert_not_called()

    def test_eight_type_analytics_and_relationships(self):
        self.eight_resources()
        app = AppTest.from_file(str(PAGE)).run()
        self.assertFalse(app.exception)
        self.assertEqual(app.metric[0].value, '9')
        self.assertEqual(self.table(app, 'Status').iloc[0]['Status'], 'booked')
        self.assertEqual(self.table(app, 'Heart rate').iloc[0]['Heart rate'], 75)
        self.assertEqual(self.table(app, 'UCUM code').iloc[0]['UCUM code'], '/min')
        self.assertEqual(self.table(app, 'ICD-10 Code').iloc[0]['Clinical Status'], 'resolved')
        self.assertEqual(self.table(app, 'MIME type').iloc[0]['Total known original bytes'], 679)
        links = self.table(app, 'Resolution')
        self.assertTrue(any(links['Resolution'] == 'Unresolved'))
        doc_links = links[links['Source type'] == 'DocumentReference']
        self.assertEqual(set(doc_links['Target type']), {'Patient', 'Practitioner', 'Observation'})
        self.assertTrue(all(doc_links['Resolution'] == 'Resolved'))
        self.collect.assert_not_called()
        self.storage.refresh_from_collection.assert_not_called()

    def test_document_content_never_rendered(self):
        self.eight_resources()
        document = self.storage.query_resources.return_value[-1]
        # Even accidentally supplied raw content must never be rendered/logged.
        document['content'][0]['attachment']['data'] = 'BASE64_PRIVATE_SENTINEL'
        document['text'] = {'div': 'NARRATIVE_PRIVATE_SENTINEL'}
        app = AppTest.from_file(str(PAGE)).run()
        self.assertFalse(app.exception)
        rendered = str([frame.value for frame in app.dataframe]) + str([item.value for item in app.markdown])
        self.assertNotIn('BASE64_PRIVATE_SENTINEL', rendered)
        self.assertNotIn('NARRATIVE_PRIVATE_SENTINEL', rendered)

    def test_missing_optional_fields_and_unassigned_references(self):
        self.eight_resources()
        self.storage.query_resources.return_value.extend([
            {'resourceType': 'Observation', 'id': 'observation-empty'},
            {'resourceType': 'Condition', 'id': 'condition-empty'},
            {'resourceType': 'DocumentReference', 'id': 'document-empty', 'context': None, 'content': None},
            {'resourceType': 'Appointment', 'id': 'appointment-empty', 'participant': None, 'meta': None},
        ])
        app = AppTest.from_file(str(PAGE)).run()
        self.assertFalse(app.exception)
        links = self.table(app, 'Resolution')
        self.assertTrue(any(links['Resolution'] == 'Not assigned'))
        documents = self.table(app, 'MIME type')
        self.assertEqual(documents[documents['MIME type'] == 'Not specified'].iloc[0]['Unknown sizes'], 1)


if __name__ == '__main__':
    unittest.main()
