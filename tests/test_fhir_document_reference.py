import base64
import unittest
from copy import deepcopy
from datetime import datetime, timezone
from unittest.mock import Mock, patch
from urllib.parse import parse_qs

import requests
from db import fhir_document_reference as m


class DocumentTests(unittest.TestCase):
    def setUp(self):
        self.now = datetime(2026, 10, 23, 9, tzinfo=timezone.utc)
        self.pdf = b'%PDF-1.4\nSYNTHETIC\n%%EOF'
        self.meta = {'tag': [{'system': m.PROJECT_TAG_SYSTEM, 'code': m.PROJECT_TAG_CODE}]}
        self.resource = {'resourceType': 'DocumentReference', 'id': 'doc-demo', 'status': 'current',
                         'subject': {'reference': 'Patient/patient-demo'}, 'author': [{'reference': 'Practitioner/doctor-demo'}],
                         'date': self.now.isoformat(), 'meta': self.meta,
                         'identifier': [{'system': m.IDENTIFIER_SYSTEM, 'value': 'synthetic-doc'}],
                         'content': [{'attachment': {'contentType': 'application/pdf', 'title': 'synthetic.pdf',
                                     'data': base64.b64encode(self.pdf).decode(), 'size': len(self.pdf)}}]}
        self.f = {}
        for key, target in [('get', 'requests.get'), ('post', 'requests.post'), ('patient', 'get_patient'),
                            ('practitioner', 'get_practitioner'), ('observation', 'get_observation')]:
            p = patch('db.fhir_document_reference.' + target)
            self.f[key] = p.start(); self.addCleanup(p.stop)
        for key, kind, identity in [('patient', 'Patient', 'patient-demo'), ('practitioner', 'Practitioner', 'doctor-demo')]:
            self.f[key].return_value = {'resourceType': kind, 'id': identity, 'meta': self.meta}
        self.f['observation'].return_value = {'resourceType': 'Observation', 'id': 'obs-demo', 'meta': self.meta, 'subject': {'reference': 'Patient/patient-demo'}}
        for key, status in [('get', 200), ('post', 201)]:
            self.f[key].return_value = Mock(status_code=status)
            self.f[key].return_value.json.return_value = deepcopy(self.resource)

    def create(self, **changes):
        args = dict(patient_id='patient-demo', practitioner_id='doctor-demo', filename='synthetic.pdf',
                    content_type='application/pdf', file_bytes=self.pdf, document_identifier='synthetic-doc', recorded_datetime=self.now)
        args.update(changes)
        return m.create_document_reference(**args)

    def echo(self, url, **kwargs):
        response = Mock(status_code=201)
        response.json.return_value = {**kwargs['json'], 'id': 'doc-demo'}
        return response

    def test_pdf_png_jpeg_roundtrip_and_download(self):
        self.f['post'].side_effect = self.echo
        for mime, data, filename in [('application/pdf', self.pdf, 'synthetic.pdf'),
                                     ('image/png', b'\x89PNG\r\n\x1a\nSYNTHETIC', 'synthetic.png'),
                                     ('image/jpeg', b'\xff\xd8\xffSYNTHETIC\xff\xd9', 'synthetic.jpg')]:
            resource = self.create(content_type=mime, file_bytes=data, filename=filename)
            self.f['get'].return_value.json.return_value = resource
            self.assertEqual(m.download_document_reference('doc-demo'), (data, mime, filename))

    def test_conditional_200_201_and_headers(self):
        for status in (200, 201):
            self.f['post'].return_value.status_code = status
            self.assertEqual(self.create(), self.resource)
        kwargs = self.f['post'].call_args.kwargs
        self.assertEqual(parse_qs(kwargs['headers']['If-None-Exist']), {'identifier': [m.IDENTIFIER_SYSTEM + '|synthetic-doc']})
        self.assertFalse(kwargs['allow_redirects']); self.assertEqual(kwargs['timeout'], 15)

    def test_invalid_file_inputs(self):
        for changes in ({'file_bytes': b''}, {'file_bytes': b'x' * (m.MAX_SIZE + 1)}, {'file_bytes': 'private'},
                        {'file_bytes': b'not pdf'}, {'content_type': 'image/png'}, {'content_type': 'text/html'}):
            with self.assertRaises(ValueError): self.create(**changes)
        self.f['post'].assert_not_called()
        self.f['patient'].assert_not_called()

    def test_filenames(self):
        for name in ('../secret.pdf', '/tmp/file.pdf', 'x\\file.pdf', '..', '', 'bad\n.pdf', '.hidden', 'CON.pdf'):
            with self.assertRaises(ValueError): self.create(filename=name)
        self.f['post'].side_effect = self.echo
        resource = self.create(filename='  synthetic:demo.pdf  ')
        self.assertEqual(resource['content'][0]['attachment']['title'], 'synthetic_demo.pdf')

    def test_strict_base64_size_and_external_url(self):
        for changes in ({'data': '%%%PRIVATE%%%'}, {'data': 'YQ==\n'}, {'data': 'YR=='}, {'size': True},
                        {'size': 1}, {'data': base64.b64encode(b'not pdf').decode()}, {'url': 'https://external.invalid/private'}):
            resource = deepcopy(self.resource)
            resource['content'][0]['attachment'].update(changes)
            self.f['get'].return_value.json.return_value = resource
            with self.assertRaises(RuntimeError): m.download_document_reference('doc-demo')
        self.assertEqual(self.f['get'].call_count, 7)  # Only configured DocumentReference GETs.
        self.f['post'].assert_not_called()

    def test_foreign_missing_participants(self):
        for key in ('patient', 'practitioner'):
            original = self.f[key].return_value
            for bad in (None, {**original, 'meta': {}}, {**original, 'id': 'other'}):
                self.f[key].return_value = bad
                with self.assertRaises(RuntimeError): self.create()
            self.f[key].return_value = original
        self.f['post'].assert_not_called()

    def test_observation_association(self):
        self.f['post'].side_effect = self.echo
        result = self.create(observation_id='obs-demo')
        self.assertEqual(result['context']['related'], [{'reference': 'Observation/obs-demo'}])
        self.f['observation'].assert_called_once_with('obs-demo')
        self.f['post'].reset_mock()
        original = self.f['observation'].return_value
        for bad in ({**original, 'meta': {}}, {**original, 'id': 'other'},
                    {**original, 'subject': {'reference': 'Patient/other'}}):
            self.f['observation'].return_value = bad
            with self.assertRaises(RuntimeError): self.create(observation_id='obs-demo')
        self.f['post'].assert_not_called()

    def test_returned_resource_and_bytes_mismatches(self):
        for field, value in [('id', 'bad/id'), ('status', 'superseded'), ('meta', {}),
                             ('subject', {'reference': 'Patient/other'}), ('author', []),
                             ('identifier', [{'system': m.IDENTIFIER_SYSTEM, 'value': 'other'}]),
                             ('date', '2026-10-23T10:00:00Z')]:
            self.f['post'].return_value.json.return_value = {**self.resource, field: value}
            with self.assertRaises(RuntimeError): self.create()
        resource = deepcopy(self.resource)
        attachment = resource['content'][0]['attachment']
        changed = self.pdf.replace(b'SYNTHETIC', b'DIFFERENT')
        attachment['data'] = base64.b64encode(changed).decode(); attachment['size'] = len(changed)
        self.f['post'].return_value.json.return_value = resource
        with self.assertRaises(RuntimeError): self.create()

    def test_search_scope_one_page_and_malformed(self):
        bundle = {'resourceType': 'Bundle', 'type': 'searchset', 'entry': [{'resource': self.resource}], 'link': [{'relation': 'next', 'url': 'not-followed'}]}
        self.f['get'].return_value.json.return_value = bundle
        self.assertEqual(m.search_document_references(), bundle)
        self.assertEqual(self.f['get'].call_count, 1)
        self.assertEqual(self.f['get'].call_args.kwargs['params']['_tag'], f'{m.PROJECT_TAG_SYSTEM}|{m.PROJECT_TAG_CODE}')
        for bad in ({}, {**bundle, 'entry': None}, {**bundle, 'entry': [{'resource': {**self.resource, 'meta': {}}}]}):
            self.f['get'].return_value.json.return_value = bad
            with self.assertRaises(RuntimeError): m.search_document_references()
        for count in (True, 0, 21):
            with self.assertRaises(ValueError): m.search_document_references(count)

    def test_ids_dates_and_generated_identifier(self):
        for identity in ('', 'bad/id', None):
            with self.assertRaises(ValueError): m.get_document_reference(identity)
        with self.assertRaises(ValueError): self.create(recorded_datetime=self.now.replace(tzinfo=None))
        self.f['post'].side_effect = self.echo
        with patch.object(m, 'uuid4', return_value='synthetic-uuid') as uuid:
            result = self.create(document_identifier=None)
            uuid.assert_called_once()
        self.assertEqual(result['identifier'][0]['value'], 'synthetic-uuid')

    def test_conflicts_network_errors_no_retries_or_leaks(self):
        errors = [requests.exceptions.Timeout('PRIVATE_SENTINEL'), requests.exceptions.ConnectionError('PRIVATE_SENTINEL'), requests.exceptions.RequestException('PRIVATE_SENTINEL')]
        errors += [requests.exceptions.HTTPError(response=Mock(status_code=status)) for status in (409, 412, 500)]
        for error in errors:
            self.f['post'].reset_mock(); self.f['post'].side_effect = error
            with self.assertRaises(RuntimeError) as caught: self.create()
            self.assertNotIn('PRIVATE_SENTINEL', str(caught.exception))
            self.assertIn('may already', str(caught.exception))
            self.assertEqual(self.f['post'].call_count, 1)

    def test_redirect_and_invalid_json(self):
        self.f['get'].return_value.status_code = 302
        with self.assertRaisesRegex(RuntimeError, 'redirects'): m.get_document_reference('doc-demo')
        self.f['post'].return_value.json.side_effect = ValueError('PRIVATE_SENTINEL')
        with self.assertRaisesRegex(RuntimeError, 'invalid JSON'): self.create()


if __name__ == '__main__':
    unittest.main()
