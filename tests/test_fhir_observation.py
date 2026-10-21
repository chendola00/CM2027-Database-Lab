import unittest
from copy import deepcopy
from datetime import datetime, timezone
from unittest.mock import Mock, patch
from urllib.parse import parse_qs

import requests
from db import fhir_observation as m


class ObservationTests(unittest.TestCase):
    def setUp(self):
        self.moment = datetime(2026, 10, 22, 9, tzinfo=timezone.utc)
        meta = {'versionId': '1', 'tag': [{'system': m.PROJECT_TAG_SYSTEM, 'code': m.PROJECT_TAG_CODE}]}
        self.resource = {
            'resourceType': 'Observation', 'id': 'observation-demo', 'status': 'final', 'meta': meta,
            'category': [{'coding': [{'system': m.CATEGORY_SYSTEM, 'code': 'vital-signs'}]}],
            'code': {'coding': [{'system': m.LOINC, 'code': '8867-4'}]},
            'subject': {'reference': 'Patient/patient-demo'},
            'performer': [{'reference': 'Practitioner/doctor-demo'}],
            'effectiveDateTime': self.moment.isoformat(),
            'valueQuantity': {'value': 72, 'unit': 'beats/minute', 'system': m.UCUM, 'code': '/min'},
            'identifier': [{'system': m.IDENTIFIER_SYSTEM, 'value': 'synthetic-measurement'}],
        }
        self.mocks = {}
        for key, target in [('get', 'requests.get'), ('post', 'requests.post'), ('put', 'requests.put'),
                            ('patient', 'get_patient'), ('practitioner', 'get_practitioner')]:
            p = patch('db.fhir_observation.' + target)
            self.mocks[key] = p.start(); self.addCleanup(p.stop)
        for key, kind, identity in [('patient', 'Patient', 'patient-demo'), ('practitioner', 'Practitioner', 'doctor-demo')]:
            self.mocks[key].return_value = {'resourceType': kind, 'id': identity, 'meta': meta}
        for key, status in [('get', 200), ('post', 201), ('put', 200)]:
            self.mocks[key].return_value = Mock(status_code=status)
            self.mocks[key].return_value.json.return_value = deepcopy(self.resource)

    def create(self):
        return m.create_heart_rate_observation('patient-demo', 'doctor-demo', self.moment, 72, 'synthetic-measurement')

    def test_creation_and_existing_match(self):
        for status in (200, 201):
            self.mocks['post'].return_value.status_code = status
            self.assertEqual(self.create(), self.resource)
        kwargs = self.mocks['post'].call_args.kwargs
        self.assertEqual(parse_qs(kwargs['headers']['If-None-Exist']), {'identifier': [m.IDENTIFIER_SYSTEM + '|synthetic-measurement']})
        self.assertIn('%7C', kwargs['headers']['If-None-Exist'])
        self.assertEqual(kwargs['json']['valueQuantity']['code'], '/min')
        self.assertEqual(kwargs['timeout'], 15)
        self.assertFalse(kwargs['allow_redirects'])

    def test_server_added_fields(self):
        enriched = deepcopy(self.resource)
        enriched['subject']['display'] = 'SYNTHETIC'
        enriched['performer'][0]['display'] = 'SYNTHETIC'
        enriched['identifier'][0]['use'] = 'usual'
        self.mocks['post'].return_value.json.return_value = enriched
        self.assertEqual(self.create(), enriched)

    def test_invalid_values(self):
        for value in (True, False, float('nan'), float('inf'), -float('inf'), 0, -1, '72', None):
            with self.assertRaises(ValueError):
                m.create_heart_rate_observation('patient-demo', 'doctor-demo', self.moment, value)
        self.mocks['post'].assert_not_called()
        self.mocks['patient'].assert_not_called()

    def test_invalid_times_ids_and_identifier(self):
        for moment in (self.moment.replace(tzinfo=None), '2026-10-22', None):
            with self.assertRaises(ValueError):
                m.create_heart_rate_observation('patient-demo', 'doctor-demo', moment, 72)
        for identity in ('', 'bad/id', None, 'x' * 65):
            with self.assertRaises(ValueError): m.get_observation(identity)
        with self.assertRaises(ValueError):
            m.create_heart_rate_observation('patient-demo', 'doctor-demo', self.moment, 72, '')
        self.mocks['post'].assert_not_called()

    def test_foreign_participants(self):
        for key in ('patient', 'practitioner'):
            original = self.mocks[key].return_value
            self.mocks[key].return_value = {**original, 'meta': {}}
            with self.assertRaises(RuntimeError): self.create()
            self.mocks[key].return_value = original
        self.mocks['post'].assert_not_called()

    def test_get_and_malformed_resources(self):
        self.assertEqual(m.get_observation('observation-demo'), self.resource)
        for changes in ({'meta': {}}, {'id': 'other'}, {'resourceType': 'Patient'},
                        {'status': 'preliminary'}, {'subject': {'reference': 'Organization/other'}},
                        {'performer': []}, {'effectiveDateTime': 'invalid'}, {'category': []},
                        {'code': {}}, {'valueQuantity': {'value': True}}, {'identifier': []}):
            self.mocks['get'].return_value.json.return_value = {**self.resource, **changes}
            with self.assertRaises(RuntimeError): m.get_observation('observation-demo')

    def test_search_scope_and_one_page(self):
        bundle = {'resourceType': 'Bundle', 'type': 'searchset', 'entry': [{'resource': self.resource}], 'link': [{'relation': 'next', 'url': 'not-followed'}]}
        self.mocks['get'].return_value.json.return_value = bundle
        self.assertEqual(m.search_observations(), bundle)
        self.assertEqual(self.mocks['get'].call_count, 1)
        self.assertEqual(self.mocks['get'].call_args.kwargs['params'], {'_tag': f'{m.PROJECT_TAG_SYSTEM}|{m.PROJECT_TAG_CODE}', '_count': 20})
        for bad in ({}, {'resourceType': 'Bundle', 'type': 'searchset', 'entry': None},
                    {'resourceType': 'Bundle', 'type': 'searchset', 'entry': [{'resource': {**self.resource, 'meta': {}}}]}):
            self.mocks['get'].return_value.json.return_value = bad
            with self.assertRaises(RuntimeError): m.search_observations()
        with self.assertRaises(ValueError): m.search_observations(True)

    def test_create_mismatch(self):
        for changes in ({'identifier': [{'system': m.IDENTIFIER_SYSTEM, 'value': 'other'}]},
                        {'status': 'amended'}, {'subject': {'reference': 'Patient/other'}},
                        {'effectiveDateTime': '2026-10-22T10:00:00Z'}, {'meta': {}}):
            self.mocks['post'].return_value.json.return_value = {**self.resource, **changes}
            with self.assertRaises(RuntimeError): self.create()

    def test_correction_preserves_fields_and_amends(self):
        for status in ('final', 'amended'):
            current = deepcopy(self.resource)
            current['status'] = status
            current['extension'] = [{'url': 'urn:synthetic:test', 'valueString': 'preserved'}]
            self.mocks['get'].return_value.json.return_value = current
            corrected = deepcopy(current)
            corrected['status'] = 'amended'; corrected['valueQuantity']['value'] = 75
            self.mocks['put'].return_value.json.return_value = corrected
            self.assertEqual(m.update_heart_rate_observation('observation-demo', self.moment, 75, '1'), corrected)
            kwargs = self.mocks['put'].call_args.kwargs
            self.assertEqual(kwargs['json'], corrected)
            self.assertEqual(kwargs['headers']['If-Match'], 'W/"1"')
            self.assertEqual(current['valueQuantity']['value'], 72)

    def test_stale_missing_version_and_status(self):
        for changes in ({'meta': {**self.resource['meta'], 'versionId': '2'}},
                        {'meta': {'tag': self.resource['meta']['tag']}}, {'status': 'cancelled'}):
            self.mocks['get'].return_value.json.return_value = {**self.resource, **changes}
            with self.assertRaises(RuntimeError):
                m.update_heart_rate_observation('observation-demo', self.moment, 75, '1')
        self.mocks['put'].assert_not_called()

    def test_updated_response_mismatch(self):
        for changes in ({'status': 'final'}, {'subject': {'reference': 'Patient/other'}},
                        {'performer': [{'reference': 'Practitioner/other'}]}, {'identifier': []}, {'meta': {}}):
            self.mocks['put'].return_value.json.return_value = {**self.resource, **changes}
            with self.assertRaises(RuntimeError):
                m.update_heart_rate_observation('observation-demo', self.moment, 75, '1')

    def test_network_errors_no_retries_or_leaks(self):
        for method in ('post', 'put'):
            for failure in (requests.exceptions.Timeout('PRIVATE_SENTINEL'), requests.exceptions.ConnectionError('PRIVATE_SENTINEL'), requests.exceptions.RequestException('PRIVATE_SENTINEL')):
                self.mocks[method].reset_mock(); self.mocks[method].side_effect = failure
                with self.assertRaises(RuntimeError) as caught:
                    if method == 'post': self.create()
                    else: m.update_heart_rate_observation('observation-demo', self.moment, 75, '1')
                self.assertEqual(self.mocks[method].call_count, 1)
                self.assertNotIn('PRIVATE_SENTINEL', str(caught.exception))

    def test_conflicts_and_json_errors(self):
        for status in (409, 412, 500):
            self.mocks['put'].side_effect = requests.exceptions.HTTPError(response=Mock(status_code=status))
            with self.assertRaisesRegex(RuntimeError, str(status)):
                m.update_heart_rate_observation('observation-demo', self.moment, 75, '1')
        self.mocks['post'].return_value.json.side_effect = ValueError('PRIVATE_SENTINEL')
        with self.assertRaisesRegex(RuntimeError, 'invalid JSON'): self.create()


if __name__ == '__main__':
    unittest.main()
