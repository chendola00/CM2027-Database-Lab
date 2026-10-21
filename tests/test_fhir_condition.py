import unittest
from copy import deepcopy
from datetime import datetime, timezone
from unittest.mock import Mock, patch
from urllib.parse import parse_qs

import requests
from db import fhir_condition as m


class ConditionTests(unittest.TestCase):
    def setUp(self):
        self.moment = datetime(2026, 10, 23, 9, tzinfo=timezone.utc)
        self.resource = {
            'resourceType': 'Condition', 'id': 'condition-demo',
            'meta': {'versionId': '1', 'tag': [{'system': m.PROJECT_TAG_SYSTEM, 'code': m.PROJECT_TAG_CODE}]},
            'code': m._coding(m.ICD10, 'I10'),
            'clinicalStatus': m._coding(m.CLINICAL_SYSTEM, 'active'),
            'verificationStatus': m._coding(m.VERIFICATION_SYSTEM, 'confirmed'),
            'subject': {'reference': 'Patient/patient-demo'},
            'recorder': {'reference': 'Practitioner/doctor-demo'},
            'recordedDate': self.moment.isoformat(),
            'identifier': [{'system': m.IDENTIFIER_SYSTEM, 'value': 'synthetic-diagnosis'}],
        }
        self.mocks = {}
        for key, target in [('get', 'requests.get'), ('post', 'requests.post'), ('put', 'requests.put'),
                            ('patient', 'get_patient'), ('practitioner', 'get_practitioner')]:
            p = patch('db.fhir_condition.' + target)
            self.mocks[key] = p.start(); self.addCleanup(p.stop)
        for key, kind, identity in [('patient', 'Patient', 'patient-demo'), ('practitioner', 'Practitioner', 'doctor-demo')]:
            self.mocks[key].return_value = {'resourceType': kind, 'id': identity, 'meta': self.resource['meta']}
        for key, status in [('get', 200), ('post', 201), ('put', 200)]:
            self.mocks[key].return_value = Mock(status_code=status)
            self.mocks[key].return_value.json.return_value = deepcopy(self.resource)
        self.resolved = deepcopy(self.resource)
        self.resolved['clinicalStatus'] = m._coding(m.CLINICAL_SYSTEM, 'resolved')
        self.resolved['meta']['versionId'] = '2'
        self.mocks['put'].return_value.json.return_value = self.resolved

    def create(self):
        return m.create_hypertension_condition('patient-demo', 'doctor-demo', self.moment, 'synthetic-diagnosis')

    def update(self):
        return m.update_condition_clinical_status('condition-demo', 'resolved', '1')

    def test_creation_existing_and_headers(self):
        for status in (200, 201):
            self.mocks['post'].return_value.status_code = status
            self.assertEqual(self.create(), self.resource)
        args = self.mocks['post'].call_args.kwargs
        self.assertEqual(parse_qs(args['headers']['If-None-Exist']), {'identifier': [m.IDENTIFIER_SYSTEM + '|synthetic-diagnosis']})
        self.assertIn('%7C', args['headers']['If-None-Exist'])
        self.assertFalse(args['allow_redirects'])
        self.assertEqual(args['timeout'], 15)
        self.assertEqual(args['json']['code']['coding'][0]['system'], m.ICD10)

    def test_generated_identifier_once(self):
        def respond(url, **kwargs):
            result = Mock(status_code=201)
            result.json.return_value = {**kwargs['json'], 'id': 'condition-demo'}
            return result
        self.mocks['post'].side_effect = respond
        with patch.object(m, 'uuid4', return_value='synthetic-uuid') as uuid:
            result = m.create_hypertension_condition('patient-demo', 'doctor-demo', self.moment)
            uuid.assert_called_once()
        self.assertEqual(result['identifier'][0]['value'], 'synthetic-uuid')

    def test_invalid_ids_dates_identifiers_no_writes(self):
        for identity in ('', None, 'bad/id', 'x' * 65):
            with self.assertRaises(ValueError): m.get_condition(identity)
        for moment in (None, '2026-10-23', self.moment.replace(tzinfo=None)):
            with self.assertRaises(ValueError):
                m.create_hypertension_condition('patient-demo', 'doctor-demo', moment)
        for token in ('', 'bad|token', 12):
            with self.assertRaises(ValueError):
                m.create_hypertension_condition('patient-demo', 'doctor-demo', self.moment, token)
        self.mocks['get'].assert_not_called()
        self.mocks['post'].assert_not_called()

    def test_foreign_or_invalid_participants(self):
        for key in ('patient', 'practitioner'):
            original = self.mocks[key].return_value
            for changes in ({'meta': {}}, {'id': 'other'}, {'resourceType': 'Organization'}):
                self.mocks[key].return_value = {**original, **changes}
                with self.assertRaises(RuntimeError): self.create()
            self.mocks[key].return_value = original
        self.mocks['post'].assert_not_called()

    def test_get_validation(self):
        self.assertEqual(m.get_condition('condition-demo'), self.resource)
        for changes in ({'meta': {}}, {'id': 'other'}, {'resourceType': 'Patient'},
                        {'code': m._coding(m.ICD10, 'other')}, {'code': m._coding('wrong', 'I10')},
                        {'clinicalStatus': {'coding': ['PRIVATE_SENTINEL']}},
                        {'verificationStatus': m._coding(m.VERIFICATION_SYSTEM, 'unconfirmed')},
                        {'subject': {'reference': 'Patient/bad/id'}}, {'recorder': {'reference': 'Organization/other'}},
                        {'recordedDate': '2026-02-30T09:00:00Z'}, {'identifier': []},
                        {'abatementDateTime': '2026-10-23T10:00:00Z'}):
            self.mocks['get'].return_value.json.return_value = {**self.resource, **changes}
            with self.assertRaises(RuntimeError) as caught: m.get_condition('condition-demo')
            self.assertNotIn('PRIVATE_SENTINEL', str(caught.exception))

    def test_create_return_mismatches(self):
        for changes in ({'identifier': [{'system': m.IDENTIFIER_SYSTEM, 'value': 'other'}]},
                        {'subject': {'reference': 'Patient/other'}},
                        {'recorder': {'reference': 'Practitioner/other'}},
                        {'recordedDate': '2026-10-23T10:00:00Z'},
                        {'clinicalStatus': m._coding(m.CLINICAL_SYSTEM, 'resolved')}):
            self.mocks['post'].return_value.json.return_value = {**self.resource, **changes}
            with self.assertRaises(RuntimeError): self.create()

    def test_server_additions_accepted(self):
        enriched = deepcopy(self.resource)
        enriched['subject']['display'] = 'SYNTHETIC'
        enriched['identifier'][0]['use'] = 'usual'
        enriched['text'] = {'status': 'generated', 'div': '<div>synthetic</div>'}
        self.mocks['post'].return_value.json.return_value = enriched
        self.assertEqual(self.create(), enriched)

    def test_search_scope_one_page_and_malformed(self):
        bundle = {'resourceType': 'Bundle', 'type': 'searchset', 'entry': [{'resource': self.resource}], 'link': [{'relation': 'next', 'url': 'not-followed'}]}
        self.mocks['get'].return_value.json.return_value = bundle
        self.assertEqual(m.search_conditions(), bundle)
        self.assertEqual(self.mocks['get'].call_count, 1)
        self.assertEqual(self.mocks['get'].call_args.kwargs['params'], {'_tag': f'{m.PROJECT_TAG_SYSTEM}|{m.PROJECT_TAG_CODE}', '_count': 20})
        for bad in ({}, {**bundle, 'entry': None}, {**bundle, 'entry': [{'resource': {**self.resource, 'meta': {}}}]}):
            self.mocks['get'].return_value.json.return_value = bad
            with self.assertRaises(RuntimeError): m.search_conditions()
        with self.assertRaises(ValueError): m.search_conditions(True)

    def test_resolution_preserves_fields(self):
        current = deepcopy(self.resource)
        current['extension'] = [{'url': 'urn:synthetic:test', 'valueString': 'preserved'}]
        current['clinicalStatus']['text'] = 'Active'
        self.mocks['get'].return_value.json.return_value = current
        returned = deepcopy(self.resolved)
        returned['extension'] = current['extension']
        self.mocks['put'].return_value.json.return_value = returned
        self.assertEqual(self.update(), returned)
        kwargs = self.mocks['put'].call_args.kwargs
        self.assertEqual(kwargs['headers']['If-Match'], 'W/"1"')
        self.assertNotIn('text', kwargs['json']['clinicalStatus'])
        for key in current:
            if key != 'clinicalStatus': self.assertEqual(kwargs['json'][key], current[key])
        self.assertEqual(current['clinicalStatus']['text'], 'Active')

    def test_invalid_transitions_and_versions(self):
        for target in ('active', 'inactive', 'remission', None):
            with self.assertRaises(ValueError): m.update_condition_clinical_status('condition-demo', target, '1')
        for current in (self.resolved, {**self.resource, 'meta': {**self.resource['meta'], 'versionId': '2'}},
                        {**self.resource, 'meta': {'tag': self.resource['meta']['tag']}}):
            self.mocks['get'].return_value.json.return_value = current
            with self.assertRaises(RuntimeError): self.update()
        self.mocks['put'].assert_not_called()

    def test_returned_resolution_validation(self):
        for changes in ({'id': 'other'}, {'meta': {}}, {'clinicalStatus': self.resource['clinicalStatus']},
                        {'subject': {'reference': 'Patient/other'}}, {'recordedDate': '2026-10-23T10:00:00Z'},
                        {'identifier': [{'system': m.IDENTIFIER_SYSTEM, 'value': 'other'}]}):
            self.mocks['put'].return_value.json.return_value = {**self.resolved, **changes}
            with self.assertRaises(RuntimeError): self.update()

    def test_conflicts_and_errors_no_retry(self):
        for status in (409, 412, 500):
            self.mocks['put'].reset_mock()
            self.mocks['put'].side_effect = requests.exceptions.HTTPError(response=Mock(status_code=status))
            with self.assertRaisesRegex(RuntimeError, str(status)): self.update()
            self.assertEqual(self.mocks['put'].call_count, 1)
        for key, call in (('post', self.create), ('put', self.update)):
            for error in (requests.exceptions.Timeout('PRIVATE_SENTINEL'), requests.exceptions.ConnectionError('PRIVATE_SENTINEL'), requests.exceptions.RequestException('PRIVATE_SENTINEL')):
                self.mocks[key].reset_mock(); self.mocks[key].side_effect = error
                with self.assertRaises(RuntimeError) as caught: call()
                self.assertNotIn('PRIVATE_SENTINEL', str(caught.exception))
                self.assertIn('may already', str(caught.exception))
                self.assertEqual(self.mocks[key].call_count, 1)

    def test_invalid_json_and_redirect(self):
        self.mocks['post'].return_value.json.side_effect = ValueError('PRIVATE_SENTINEL')
        with self.assertRaisesRegex(RuntimeError, 'invalid JSON'): self.create()
        self.mocks['get'].return_value.status_code = 302
        with self.assertRaisesRegex(RuntimeError, 'redirects'): m.get_condition('condition-demo')


if __name__ == '__main__':
    unittest.main()
