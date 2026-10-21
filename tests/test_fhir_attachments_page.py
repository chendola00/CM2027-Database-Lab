import base64
import unittest
from copy import deepcopy
from pathlib import Path
from unittest.mock import Mock, patch

from streamlit.testing.v1 import AppTest
from db.fhir_document_reference import IDENTIFIER_SYSTEM, MAX_SIZE

PAGE = Path(__file__).resolve().parents[1] / 'pages/17_fhir_attachments.py'


class AttachmentPageTests(unittest.TestCase):
    def setUp(self):
        self.f = {}
        for module, names in (
            ('db.fhir_document_reference', ('search_document_references', 'get_document_reference', 'download_document_reference', 'create_document_reference')),
            ('db.fhir_patient', ('search_patients',)), ('db.fhir_practitioner', ('search_practitioners',)),
            ('db.fhir_observation', ('search_observations', 'get_observation')),
        ):
            for name in names:
                p = patch(module + '.' + name)
                self.f[name] = p.start(); self.addCleanup(p.stop)
        self.data = b'%PDF-1.4\nSYNTHETIC\n%%EOF'
        self.upload = Mock(name='upload')
        self.upload.name = 'synthetic.pdf'; self.upload.type = 'application/pdf'
        self.upload.size = len(self.data); self.upload.getvalue.return_value = self.data
        self.upload_patch = patch('streamlit.file_uploader', return_value=self.upload)
        self.uploader = self.upload_patch.start(); self.addCleanup(self.upload_patch.stop)
        self.resource = {'id': 'document-demo', 'status': 'current', 'subject': {'reference': 'Patient/patient-demo'},
                         'author': [{'reference': 'Practitioner/doctor-demo'}], 'date': '2026-10-23T08:30:00Z',
                         'identifier': [], 'content': [{'attachment': {'title': 'synthetic.pdf', 'contentType': 'application/pdf',
                         'size': len(self.data), 'data': base64.b64encode(self.data).decode()}}]}
        self.f['search_document_references'].return_value = {'entry': [{'resource': self.resource}]}
        self.f['get_document_reference'].return_value = self.resource
        self.f['download_document_reference'].return_value = (self.data, 'application/pdf', 'synthetic.pdf')
        self.f['create_document_reference'].return_value = {'id': 'created-demo'}
        for name, identity in (('search_patients', 'patient-demo'), ('search_practitioners', 'doctor-demo')):
            self.f[name].return_value = {'entry': [{'resource': {'id': identity}}]}
        self.observation = {'id': 'obs-demo', 'subject': {'reference': 'Patient/patient-demo'}}
        self.f['search_observations'].return_value = {'entry': [{'resource': self.observation}]}
        self.f['get_observation'].return_value = self.observation
        self.app = AppTest.from_file(str(PAGE)).run()

    def click(self, label):
        next(b for b in self.app.button if b.label == label).click().run()
        self.assertFalse(self.app.exception)

    def prepare(self, observation=False):
        self.app.selectbox[0].select('patient-demo')
        self.app.selectbox[1].select('doctor-demo')
        self.app.run()
        if observation: self.app.selectbox[2].select('obs-demo')
        self.click('Preview Upload')

    def test_list_stockholm_and_no_writes(self):
        self.assertFalse(self.app.exception)
        row = self.app.dataframe[0].value.iloc[0]
        self.assertEqual(row['Recorded (Stockholm)'], '2026-10-23, 10:30')
        self.assertNotIn('data', self.app.dataframe[0].value.columns)
        self.click('Refresh Attachments and Participants')
        self.f['create_document_reference'].assert_not_called()
        self.f['download_document_reference'].assert_not_called()

    def test_preview_confirmation_stable_context(self):
        self.prepare(observation=True)
        before = dict(self.app.session_state['attachment_preview'])
        self.app.run()
        self.assertEqual(self.app.session_state['attachment_preview'], before)
        self.f['create_document_reference'].assert_not_called()
        self.click('Confirm Upload')
        call = self.f['create_document_reference'].call_args
        self.assertEqual(call.args[4], self.data)
        self.assertEqual(call.kwargs['document_identifier'], before['token'])
        self.assertEqual(call.kwargs['recorded_datetime'], before['recorded'])
        self.assertEqual(call.kwargs['observation_id'], 'obs-demo')
        self.assertNotIn('attachment_pending', self.app.session_state.filtered_state)

    def test_types_sizes_and_signatures(self):
        for mime, data in (('application/pdf', self.data), ('image/png', b'\x89PNG\r\n\x1a\nSYNTHETIC'), ('image/jpeg', b'\xff\xd8\xffSYNTHETIC')):
            self.upload.type = mime; self.upload.getvalue.return_value = data; self.upload.size = len(data)
            self.prepare()
            self.assertIn('attachment_preview', self.app.session_state.filtered_state)
        for mime, data, size in (('text/html', b'<html>', 6), ('image/png', self.data, len(self.data)),
                                 ('application/pdf', b'', 0), ('application/pdf', self.data, MAX_SIZE + 1)):
            self.upload.type = mime; self.upload.getvalue.return_value = data; self.upload.size = size
            self.click('Preview Upload')
            self.assertTrue(self.app.error)
            self.assertNotIn('attachment_preview', self.app.session_state.filtered_state)
        self.f['create_document_reference'].assert_not_called()

    def test_selection_mismatch_and_invalidation(self):
        self.click('Preview Upload')
        self.assertTrue(self.app.error)
        self.prepare()
        self.app.selectbox[1].select(None).run()
        self.assertNotIn('attachment_preview', self.app.session_state.filtered_state)
        self.f['get_observation'].return_value = {'id': 'obs-demo', 'subject': {'reference': 'Patient/other'}}
        self.prepare(observation=True)
        self.assertTrue(self.app.error)
        self.f['create_document_reference'].assert_not_called()

    def test_file_change_callback_invalidates_preview(self):
        self.prepare()
        callback = self.uploader.call_args.kwargs['on_change']
        # Exercise the actual registered uploader callback without a live upload.
        state = {'attachment_preview': {'data': self.data},
                 'attachment_pending': {'token': 'retained-synthetic-token'}}
        with patch('streamlit.session_state', state):
            callback()
        self.assertNotIn('attachment_preview', state)
        self.assertIn('attachment_pending', state)

    def test_uncertain_upload_recovery_exact_content(self):
        self.prepare()
        pending = dict(self.app.session_state['attachment_preview'])
        self.f['create_document_reference'].side_effect = RuntimeError('PRIVATE_SENTINEL')
        self.click('Confirm Upload')
        self.click('Refresh Attachments and Participants')
        self.assertEqual(self.app.session_state['attachment_pending'], pending)
        self.assertTrue(next(b for b in self.app.button if b.label == 'Preview Upload').disabled)
        self.app.text_input(key='attachment_recovery_id').set_value('document-demo')
        self.click('Verify Pending Upload (GET only)')
        self.assertIn('attachment_pending', self.app.session_state.filtered_state)
        recovered = deepcopy(self.resource)
        recovered['identifier'] = [{'system': IDENTIFIER_SYSTEM, 'value': pending['token']}]
        recovered['date'] = pending['recorded'].isoformat()
        self.f['get_document_reference'].return_value = recovered
        self.f['download_document_reference'].return_value = (b'wrong bytes', 'application/pdf', 'synthetic.pdf')
        self.click('Verify Pending Upload (GET only)')
        self.assertIn('attachment_pending', self.app.session_state.filtered_state)
        self.f['download_document_reference'].return_value = (self.data, 'application/pdf', 'synthetic.pdf')
        self.click('Verify Pending Upload (GET only)')
        self.assertNotIn('attachment_pending', self.app.session_state.filtered_state)
        self.assertEqual(self.f['create_document_reference'].call_count, 1)
        self.assertNotIn('PRIVATE_SENTINEL', str([e.value for e in self.app.error]))

    def test_download_explicit_integrity_and_id_changes(self):
        self.app.text_input(key='attachment_download_id').set_value('document-demo')
        self.click('Load Document')
        self.assertEqual(self.app.session_state['attachment_download']['data'], self.data)
        self.assertEqual(len(self.app.get('download_button')), 1)
        self.app.text_input(key='attachment_download_id').set_value('other').run()
        self.assertNotIn('attachment_download', self.app.session_state.filtered_state)
        self.f['download_document_reference'].return_value = (b'wrong', 'application/pdf', 'synthetic.pdf')
        self.click('Load Document')
        self.assertTrue(self.app.error)
        self.assertNotIn('attachment_download', self.app.session_state.filtered_state)

    def test_sanitized_read_errors_and_empty(self):
        self.f['get_document_reference'].side_effect = RuntimeError('PRIVATE_SENTINEL')
        self.app.text_input(key='attachment_download_id').set_value('document-demo')
        self.click('Load Document')
        self.assertNotIn('PRIVATE_SENTINEL', self.app.error[0].value)
        self.f['search_document_references'].return_value = {'entry': []}
        self.click('Refresh Attachments and Participants')
        self.assertFalse(self.app.dataframe)
        self.f['create_document_reference'].assert_not_called()


if __name__ == '__main__':
    unittest.main()
