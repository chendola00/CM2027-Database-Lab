import unittest
from copy import deepcopy
from datetime import datetime, timedelta, timezone
from unittest.mock import Mock, patch
from urllib.parse import parse_qs

import requests

from db import fhir_appointment as m


class AppointmentTests(unittest.TestCase):
    def setUp(self):
        self.start = datetime(2026, 10, 22, 9, tzinfo=timezone(timedelta(hours=2)))
        self.end = self.start + timedelta(minutes=30)
        self.tag = {'tag': [{'system': m.PROJECT_TAG_SYSTEM, 'code': m.PROJECT_TAG_CODE}], 'versionId': '1'}
        self.patient = {'resourceType': 'Patient', 'id': 'patient-demo', 'meta': self.tag}
        self.practitioner = {'resourceType': 'Practitioner', 'id': 'doctor-demo', 'meta': self.tag}
        self.role = {
            'resourceType': 'Appointment', 'id': 'appointment-demo', 'meta': deepcopy(self.tag),
            'status': 'booked', 'start': self.start.astimezone(timezone.utc).isoformat(),
            'end': self.end.astimezone(timezone.utc).isoformat(),
            'participant': [
                {'actor': {'reference': 'Patient/patient-demo'}, 'status': 'accepted'},
                {'actor': {'reference': 'Practitioner/doctor-demo'}, 'status': 'accepted'},
            ],
            'identifier': [{'system': m.BOOKING_IDENTIFIER_SYSTEM, 'value': 'synthetic-booking'}],
        }
        self.mocks = {}
        for name, target in [('get', 'requests.get'), ('post', 'requests.post'), ('put', 'requests.put'),
                             ('patient', 'get_patient'), ('practitioner', 'get_practitioner')]:
            p = patch('db.fhir_appointment.' + target)
            self.mocks[name] = p.start()
            self.addCleanup(p.stop)
        self.mocks['patient'].return_value = self.patient
        self.mocks['practitioner'].return_value = self.practitioner
        for name, status in [('get', 200), ('post', 201), ('put', 200)]:
            self.mocks[name].return_value = Mock(status_code=status)
            self.mocks[name].return_value.json.return_value = deepcopy(self.role)

    def create(self, **kwargs):
        return m.create_appointment('patient-demo', 'doctor-demo', self.start, self.end,
                                    booking_identifier='synthetic-booking', **kwargs)

    def test_get_identity_tag_and_settings(self):
        self.assertEqual(m.get_appointment('appointment-demo'), self.role)
        kwargs = self.mocks['get'].call_args.kwargs
        self.assertEqual(kwargs['timeout'], 15)
        self.assertFalse(kwargs['allow_redirects'])
        for bad in ({**self.role, 'id': 'other'}, {**self.role, 'meta': {}},
                    {**self.role, 'resourceType': 'Patient'}, {**self.role, 'participant': []}):
            self.mocks['get'].return_value.json.return_value = bad
            with self.assertRaises(RuntimeError): m.get_appointment('appointment-demo')

    def test_invalid_ids(self):
        for value in ('', 'bad/id', 'x' * 65, None, 12):
            with self.assertRaises(ValueError): m.get_appointment(value)
        self.mocks['get'].assert_not_called()

    def test_search_one_page(self):
        bundle = {'resourceType': 'Bundle', 'type': 'searchset', 'entry': [{'resource': self.role}],
                  'link': [{'relation': 'next', 'url': 'not-followed'}]}
        self.mocks['get'].return_value.json.return_value = bundle
        self.assertEqual(m.search_appointments(), bundle)
        self.assertEqual(self.mocks['get'].call_count, 1)
        self.assertEqual(self.mocks['get'].call_args.kwargs['params']['_tag'], f'{m.PROJECT_TAG_SYSTEM}|{m.PROJECT_TAG_CODE}')

    def test_bad_searches(self):
        for value in (True, 0, -1, '20'):
            with self.assertRaises(ValueError): m.search_appointments(value)
        for bad in ({}, {'resourceType': 'Bundle', 'type': 'searchset', 'entry': None},
                    {'resourceType': 'Bundle', 'type': 'searchset', 'entry': [{'resource': {**self.role, 'meta': {}}}]}):
            self.mocks['get'].return_value.json.return_value = bad
            with self.assertRaises(RuntimeError): m.search_appointments()

    def test_create_and_conditional_existing(self):
        for status in (200, 201):
            self.mocks['post'].return_value.status_code = status
            self.assertEqual(self.create(), self.role)
        kwargs = self.mocks['post'].call_args.kwargs
        self.assertEqual(parse_qs(kwargs['headers']['If-None-Exist']),
                         {'identifier': [m.BOOKING_IDENTIFIER_SYSTEM + '|synthetic-booking']})
        self.assertEqual(kwargs['json']['participant'], self.role['participant'])
        self.assertNotIn('active', kwargs['json'])

    def test_server_added_fields_and_reordered_participants(self):
        enriched = deepcopy(self.role)
        enriched['text'] = {'status': 'generated', 'div': '<div>synthetic</div>'}
        enriched['participant'].reverse()
        for participant in enriched['participant']:
            participant['id'] = 'server-element'
            participant['actor']['display'] = 'SYNTHETIC display'
            participant['required'] = 'required'
        enriched['identifier'][0]['use'] = 'usual'
        for status in (200, 201):
            self.mocks['post'].return_value.status_code = status
            self.mocks['post'].return_value.json.return_value = enriched
            self.assertEqual(self.create(), enriched)

    def test_missing_extra_changed_or_duplicate_participants_rejected(self):
        original = self.role['participant']
        changed = deepcopy(original)
        changed[0]['actor']['reference'] = 'Patient/other'
        declined = deepcopy(original)
        declined[1]['status'] = 'declined'
        for participants in (original[:1], original + [original[0]], changed, declined,
                             [original[0], original[0]]):
            self.mocks['post'].return_value.json.return_value = {**self.role, 'participant': participants}
            with self.assertRaises(RuntimeError): self.create()

    def test_conditional_header_exact_encoding_and_existing_mismatch(self):
        self.create()
        header = self.mocks['post'].call_args.kwargs['headers']['If-None-Exist']
        self.assertIn('%3A', header)
        self.assertIn('%7C', header)
        self.assertNotIn('|', header)
        self.assertEqual(parse_qs(header)['identifier'],
                         [m.BOOKING_IDENTIFIER_SYSTEM + '|synthetic-booking'])
        self.mocks['post'].return_value.status_code = 200
        wrong = deepcopy(self.role)
        wrong['identifier'][0]['value'] = 'other'
        self.mocks['post'].return_value.json.return_value = wrong
        with self.assertRaises(RuntimeError): self.create()

    def test_non_booked_reschedule_refused_before_put(self):
        for status in ('cancelled', 'fulfilled', 'pending', 'proposed', 'arrived',
                       'noshow', 'entered-in-error', 'checked-in', 'waitlist'):
            self.mocks['get'].return_value.json.return_value = {**self.role, 'status': status}
            with self.assertRaisesRegex(RuntimeError, 'Only booked'):
                m.update_appointment('appointment-demo', self.start, self.end, '1')
        self.mocks['put'].assert_not_called()
        self.mocks['patient'].assert_not_called()

    def test_malformed_responses_have_data_free_errors(self):
        sentinel = 'PRIVATE_SENTINEL'
        malformed = [None, [], {'resourceType': sentinel},
                     {**self.role, 'status': [sentinel]},
                     {**self.role, 'participant': [{'status': {sentinel: True}}]},
                     {**self.role, 'meta': {'tag': sentinel}},
                     {**self.role, 'identifier': [sentinel]}]
        for bad in malformed:
            self.mocks['post'].return_value.json.return_value = bad
            with self.assertRaises(RuntimeError) as caught:
                self.create()
            self.assertNotIn(sentinel, str(caught.exception))
        self.mocks['get'].return_value.json.return_value = {**self.role, 'status': [sentinel]}
        with self.assertRaises(RuntimeError) as caught:
            m.get_appointment('appointment-demo')
        self.assertNotIn(sentinel, str(caught.exception))

    def test_generated_identifier_once(self):
        def respond(url, **kwargs):
            result = Mock(status_code=201)
            result.json.return_value = {**kwargs['json'], 'id': 'appointment-demo'}
            return result
        self.mocks['post'].side_effect = respond
        with patch.object(m, 'uuid4', return_value='synthetic-uuid') as uuid:
            result = m.create_appointment('patient-demo', 'doctor-demo', self.start, self.end)
            uuid.assert_called_once()
        self.assertEqual(result['identifier'][0]['value'], 'synthetic-uuid')

    def test_invalid_intervals_no_writes(self):
        for start, end in ((self.start, self.start), (self.end, self.start),
                           (self.start.replace(tzinfo=None), self.end), ('invalid', self.end)):
            with self.assertRaises(ValueError):
                m.create_appointment('patient-demo', 'doctor-demo', start, end)
        self.mocks['post'].assert_not_called()
        self.mocks['patient'].assert_not_called()

    def test_foreign_participants(self):
        for name in ('patient', 'practitioner'):
            original = self.mocks[name].return_value
            self.mocks[name].return_value = {**original, 'meta': {}}
            with self.assertRaises(RuntimeError): self.create()
            self.mocks[name].return_value = original
        self.mocks['post'].assert_not_called()

    def test_returned_booking_mismatch(self):
        for changes in ({'identifier': []}, {'participant': []}, {'start': 'invalid'},
                        {'meta': {}}, {'id': 'bad/id'}, {'status': 'cancelled'}):
            self.mocks['post'].return_value.json.return_value = {**self.role, **changes}
            with self.assertRaises(RuntimeError): self.create()

    def test_ambiguous_errors_no_retry(self):
        for error in (requests.exceptions.Timeout(), requests.exceptions.ConnectionError(), requests.exceptions.RequestException()):
            self.mocks['post'].reset_mock()
            self.mocks['post'].side_effect = error
            with self.assertRaisesRegex(RuntimeError, 'may already have succeeded'): self.create()
            self.assertEqual(self.mocks['post'].call_count, 1)

    def test_update_preserves_fields_and_version(self):
        self.role['extension'] = [{'url': 'urn:synthetic:test', 'valueString': 'preserve'}]
        self.mocks['get'].return_value.json.return_value = deepcopy(self.role)
        updated = {**deepcopy(self.role), 'start': (self.start + timedelta(hours=1)).astimezone(timezone.utc).isoformat(),
                   'end': (self.end + timedelta(hours=1)).astimezone(timezone.utc).isoformat()}
        self.mocks['put'].return_value.json.return_value = updated
        self.assertEqual(m.update_appointment('appointment-demo', self.start + timedelta(hours=1), self.end + timedelta(hours=1), '1'), updated)
        kwargs = self.mocks['put'].call_args.kwargs
        self.assertEqual(kwargs['headers']['If-Match'], 'W/"1"')
        self.assertEqual(kwargs['json'], updated)
        self.assertEqual(self.role['start'], self.start.astimezone(timezone.utc).isoformat())

    def test_stale_or_missing_version(self):
        for version in ('2', None):
            current = deepcopy(self.role)
            current['meta']['versionId'] = version
            self.mocks['get'].return_value.json.return_value = current
            with self.assertRaises(RuntimeError): m.update_appointment('appointment-demo', self.start, self.end, '1')
        self.mocks['put'].assert_not_called()

    def test_conflicts_and_http_errors(self):
        for status in (409, 412, 500):
            self.mocks['put'].reset_mock()
            self.mocks['put'].side_effect = requests.exceptions.HTTPError(response=Mock(status_code=status))
            with self.assertRaisesRegex(RuntimeError, str(status)):
                m.update_appointment('appointment-demo', self.start, self.end, '1')
            self.assertEqual(self.mocks['put'].call_count, 1)

    def test_update_return_validation(self):
        for changes in ({'id': 'wrong'}, {'meta': {}}, {'participant': []}, {'end': 'invalid'}):
            self.mocks['put'].return_value.json.return_value = {**self.role, **changes}
            with self.assertRaises(RuntimeError): m.update_appointment('appointment-demo', self.start, self.end, '1')

    def test_invalid_json_and_redirect(self):
        self.mocks['post'].return_value.json.side_effect = ValueError('private body')
        with self.assertRaisesRegex(RuntimeError, 'invalid JSON'): self.create()
        self.mocks['get'].return_value.status_code = 302
        with self.assertRaisesRegex(RuntimeError, 'redirects'): m.get_appointment('appointment-demo')


if __name__ == '__main__':
    unittest.main()
