import unittest
from copy import deepcopy
from datetime import date, time
from pathlib import Path
from unittest.mock import patch

from streamlit.testing.v1 import AppTest
from db.fhir_observation import IDENTIFIER_SYSTEM


PAGE = Path(__file__).resolve().parents[1] / 'pages/15_fhir_observations.py'


class ObservationPageTests(unittest.TestCase):
    def setUp(self):
        self.f = {}
        for module, names in (
            ('db.fhir_observation', ('search_observations', 'get_observation', 'create_heart_rate_observation', 'update_heart_rate_observation')),
            ('db.fhir_patient', ('search_patients',)), ('db.fhir_practitioner', ('search_practitioners',)),
        ):
            for name in names:
                p = patch(module + '.' + name)
                self.f[name] = p.start(); self.addCleanup(p.stop)
        self.resource = {'id': 'observation-demo', 'status': 'amended', 'meta': {'versionId': '2'},
                         'subject': {'reference': 'Patient/patient-demo'},
                         'performer': [{'reference': 'Practitioner/doctor-demo'}],
                         'effectiveDateTime': '2026-10-23T08:30:00Z', 'valueQuantity': {'value': 75},
                         'identifier': []}
        self.f['search_observations'].return_value = {'entry': [{'resource': self.resource}]}
        self.f['get_observation'].return_value = self.resource
        self.f['create_heart_rate_observation'].return_value = {'id': 'created-demo'}
        self.f['update_heart_rate_observation'].return_value = {'id': 'observation-demo'}
        for name, identity in (('search_patients', 'patient-demo'), ('search_practitioners', 'doctor-demo')):
            self.f[name].return_value = {'entry': [{'resource': {'id': identity}}]}
        self.app = AppTest.from_file(str(PAGE)).run()

    def click(self, label):
        next(b for b in self.app.button if b.label == label).click().run()
        self.assertFalse(self.app.exception)

    def prepare(self):
        self.app.selectbox[0].select('patient-demo')
        self.app.selectbox[1].select('doctor-demo')
        self.click('Preview Measurement')

    def load(self):
        self.app.text_input(key='obs_id').set_value('observation-demo')
        self.click('Load Observation')

    def test_load_list_local_time_and_no_writes(self):
        self.assertFalse(self.app.exception)
        table = self.app.dataframe[0].value
        self.assertEqual(table.iloc[0]['Date'], '2026-10-23')
        self.assertEqual(table.iloc[0]['Time'], '10:30')
        self.f['create_heart_rate_observation'].assert_not_called()
        self.f['update_heart_rate_observation'].assert_not_called()
        self.click('Refresh Observations and Participants')
        self.f['create_heart_rate_observation'].assert_not_called()

    def test_create_explicit_and_token_retained_across_reruns(self):
        self.prepare()
        token = self.app.session_state['obs_create_preview']['token']
        self.app.run()
        self.assertEqual(token, self.app.session_state['obs_create_preview']['token'])
        self.f['create_heart_rate_observation'].assert_not_called()
        self.click('Confirm Create Observation')
        self.assertEqual(self.f['create_heart_rate_observation'].call_args.kwargs['measurement_identifier'], token)
        self.assertNotIn('obs_create_preview', self.app.session_state.filtered_state)
        self.assertNotIn('obs_pending_attempt', self.app.session_state.filtered_state)

    def test_input_changes_clear_create_preview(self):
        self.prepare()
        self.app.number_input(key='obs_value').set_value(80.0).run()
        self.assertNotIn('obs_create_preview', self.app.session_state.filtered_state)
        self.f['create_heart_rate_observation'].assert_not_called()

    def test_required_and_invalid_value(self):
        self.click('Preview Measurement')
        self.assertTrue(self.app.error)
        self.app.selectbox[0].select('patient-demo')
        self.app.selectbox[1].select('doctor-demo')
        self.app.number_input(key='obs_value').set_value(0.0)
        self.click('Preview Measurement')
        self.assertTrue(self.app.error)
        self.f['create_heart_rate_observation'].assert_not_called()

    def test_dst_rejection_and_winter_conversion(self):
        self.app.selectbox[0].select('patient-demo')
        self.app.selectbox[1].select('doctor-demo')
        for day in (date(2026, 3, 29), date(2026, 10, 25)):
            self.app.date_input(key='obs_date').set_value(day)
            self.app.time_input(key='obs_time').set_value(time(2, 30))
            self.click('Preview Measurement')
            self.assertIn('daylight saving', self.app.error[0].value)
        self.app.date_input(key='obs_date').set_value(date(2026, 12, 1))
        self.app.time_input(key='obs_time').set_value(time(10, 30))
        self.click('Preview Measurement')
        self.assertEqual(self.app.session_state['obs_create_preview']['moment'].hour, 9)

    def test_ambiguous_create_requires_matching_get(self):
        self.prepare()
        token = self.app.session_state['obs_create_preview']['token']
        self.f['create_heart_rate_observation'].side_effect = RuntimeError('PRIVATE_SENTINEL')
        self.click('Confirm Create Observation')
        self.assertEqual(self.app.session_state['obs_pending_attempt']['token'], token)
        self.assertNotIn('PRIVATE_SENTINEL', str([e.value for e in self.app.error]))
        self.app.number_input(key='obs_value').set_value(80.0).run()
        self.assertEqual(self.app.session_state['obs_pending_attempt']['token'], token)
        self.assertTrue(next(b for b in self.app.button if b.label == 'Preview Measurement').disabled)
        self.app.text_input(key='obs_recovery_id').set_value('observation-demo')
        self.click('Verify Existing Observation (GET only)')
        self.assertIn('obs_pending_attempt', self.app.session_state.filtered_state)
        verified = deepcopy(self.resource)
        verified['identifier'] = [{'system': IDENTIFIER_SYSTEM, 'value': token}]
        self.f['get_observation'].return_value = verified
        self.click('Verify Existing Observation (GET only)')
        self.assertNotIn('obs_pending_attempt', self.app.session_state.filtered_state)
        self.assertEqual(self.f['create_heart_rate_observation'].call_count, 1)

    def test_correction_version_and_preview_invalidation(self):
        self.load()
        self.app.number_input(key='obs_edit_value').set_value(78.0)
        self.click('Preview Correction')
        self.f['update_heart_rate_observation'].assert_not_called()
        self.app.number_input(key='obs_edit_value').set_value(79.0).run()
        self.assertNotIn('obs_correction_preview', self.app.session_state.filtered_state)
        self.click('Preview Correction')
        self.click('Confirm Correction')
        args = self.f['update_heart_rate_observation'].call_args.args
        self.assertEqual((args[0], args[2], args[3]), ('observation-demo', 79.0, '2'))
        self.assertNotIn('obs_loaded', self.app.session_state.filtered_state)

    def test_stale_id_and_write_failure_require_reload(self):
        self.load()
        self.click('Preview Correction')
        self.app.text_input(key='obs_id').set_value('other').run()
        self.assertNotIn('obs_loaded', self.app.session_state.filtered_state)
        self.load()
        self.click('Preview Correction')
        self.f['update_heart_rate_observation'].side_effect = RuntimeError('PRIVATE_SENTINEL')
        self.click('Confirm Correction')
        self.assertNotIn('obs_loaded', self.app.session_state.filtered_state)
        self.assertNotIn('PRIVATE_SENTINEL', str([e.value for e in self.app.error]))


if __name__ == '__main__':
    unittest.main()
