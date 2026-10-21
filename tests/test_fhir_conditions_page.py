import unittest
from copy import deepcopy
from datetime import date, time
from pathlib import Path
from unittest.mock import patch

from streamlit.testing.v1 import AppTest
from db import fhir_condition as m


PAGE = Path(__file__).resolve().parents[1] / 'pages/16_fhir_conditions.py'


class ConditionPageTests(unittest.TestCase):
    def setUp(self):
        self.f = {}
        for module, names in (
            ('db.fhir_condition', ('search_conditions', 'get_condition', 'create_hypertension_condition', 'update_condition_clinical_status')),
            ('db.fhir_patient', ('search_patients',)), ('db.fhir_practitioner', ('search_practitioners',)),
        ):
            for name in names:
                p = patch(module + '.' + name)
                self.f[name] = p.start(); self.addCleanup(p.stop)
        self.resource = {
            'id': 'condition-demo', 'meta': {'versionId': '2'},
            'code': m._coding(m.ICD10, 'I10'), 'clinicalStatus': m._coding(m.CLINICAL_SYSTEM, 'active'),
            'verificationStatus': m._coding(m.VERIFICATION_SYSTEM, 'confirmed'),
            'subject': {'reference': 'Patient/patient-demo'}, 'recorder': {'reference': 'Practitioner/doctor-demo'},
            'recordedDate': '2026-10-23T08:30:00Z', 'identifier': [],
        }
        self.f['search_conditions'].return_value = {'entry': [{'resource': self.resource}]}
        self.f['get_condition'].return_value = self.resource
        self.f['create_hypertension_condition'].return_value = {'id': 'created-demo'}
        self.f['update_condition_clinical_status'].return_value = {'id': 'condition-demo'}
        for name, identity in (('search_patients', 'patient-demo'), ('search_practitioners', 'doctor-demo')):
            self.f[name].return_value = {'entry': [{'resource': {'id': identity}}]}
        self.app = AppTest.from_file(str(PAGE)).run()

    def click(self, label):
        next(b for b in self.app.button if b.label == label).click().run()
        self.assertFalse(self.app.exception)

    def prepare(self):
        self.app.selectbox[0].select('patient-demo')
        self.app.selectbox[1].select('doctor-demo')
        self.click('Preview Diagnosis')

    def load(self):
        self.app.text_input(key='condition_id').set_value('condition-demo')
        self.click('Load Condition')

    def test_list_local_time_and_no_writes(self):
        self.assertFalse(self.app.exception)
        row = self.app.dataframe[0].value.iloc[0]
        self.assertEqual(row['Recorded Date'], '2026-10-23')
        self.assertEqual(row['Recorded Time'], '10:30')
        self.assertEqual(row['ICD-10 Code'], 'I10')
        self.assertEqual(row['Verification Status'], 'confirmed')
        self.click('Refresh Conditions and Participants')
        self.f['create_hypertension_condition'].assert_not_called()
        self.f['update_condition_clinical_status'].assert_not_called()

    def test_create_confirmation_and_identifier_retention(self):
        self.prepare()
        token = self.app.session_state['condition_create_preview']['token']
        self.app.run()
        self.assertEqual(token, self.app.session_state['condition_create_preview']['token'])
        self.f['create_hypertension_condition'].assert_not_called()
        self.click('Confirm Create Condition')
        self.assertEqual(self.f['create_hypertension_condition'].call_args.kwargs['diagnosis_identifier'], token)
        self.assertNotIn('condition_pending_attempt', self.app.session_state.filtered_state)
        self.assertNotIn('condition_create_preview', self.app.session_state.filtered_state)

    def test_selection_and_input_changes(self):
        self.click('Preview Diagnosis')
        self.assertTrue(self.app.error)
        self.prepare()
        self.app.time_input(key='condition_time').set_value(time(11)).run()
        self.assertNotIn('condition_create_preview', self.app.session_state.filtered_state)
        self.f['create_hypertension_condition'].assert_not_called()

    def test_dst_rejected_and_winter_time(self):
        self.app.selectbox[0].select('patient-demo')
        self.app.selectbox[1].select('doctor-demo')
        for day in (date(2026, 3, 29), date(2026, 10, 25)):
            self.app.date_input(key='condition_date').set_value(day)
            self.app.time_input(key='condition_time').set_value(time(2, 30))
            self.click('Preview Diagnosis')
            self.assertIn('daylight saving', self.app.error[0].value)
        self.app.date_input(key='condition_date').set_value(date(2026, 12, 1))
        self.app.time_input(key='condition_time').set_value(time(10, 30))
        self.click('Preview Diagnosis')
        self.assertEqual(self.app.session_state['condition_create_preview']['moment'].hour, 9)

    def test_uncertain_creation_requires_matching_get(self):
        self.prepare()
        token = self.app.session_state['condition_create_preview']['token']
        self.f['create_hypertension_condition'].side_effect = RuntimeError('PRIVATE_SENTINEL')
        self.click('Confirm Create Condition')
        self.assertEqual(self.app.session_state['condition_pending_attempt']['token'], token)
        self.assertNotIn('PRIVATE_SENTINEL', str([e.value for e in self.app.error]))
        self.app.time_input(key='condition_time').set_value(time(12)).run()
        self.click('Refresh Conditions and Participants')
        self.assertEqual(self.app.session_state['condition_pending_attempt']['token'], token)
        self.assertTrue(next(b for b in self.app.button if b.label == 'Preview Diagnosis').disabled)
        self.app.text_input(key='condition_recovery_id').set_value('condition-demo')
        self.click('Verify Existing Condition (GET only)')
        self.assertIn('condition_pending_attempt', self.app.session_state.filtered_state)
        recovered = deepcopy(self.resource)
        recovered['identifier'] = [{'system': m.IDENTIFIER_SYSTEM, 'value': token}]
        self.f['get_condition'].return_value = recovered
        self.click('Verify Existing Condition (GET only)')
        self.assertNotIn('condition_pending_attempt', self.app.session_state.filtered_state)
        self.assertEqual(self.f['create_hypertension_condition'].call_count, 1)

    def test_resolution_confirmation_and_version(self):
        self.load()
        self.click('Preview Resolution')
        self.f['update_condition_clinical_status'].assert_not_called()
        self.click('Confirm Resolve Condition')
        self.f['update_condition_clinical_status'].assert_called_once_with('condition-demo', 'resolved', '2')
        self.assertNotIn('condition_loaded', self.app.session_state.filtered_state)
        self.assertNotIn('condition_resolve_preview', self.app.session_state.filtered_state)

    def test_id_change_invalidates_preview(self):
        self.load()
        self.click('Preview Resolution')
        self.app.text_input(key='condition_id').set_value('other').run()
        self.assertNotIn('condition_loaded', self.app.session_state.filtered_state)
        self.assertNotIn('condition_resolve_preview', self.app.session_state.filtered_state)

    def test_resolved_not_available_and_missing_version(self):
        self.resource['clinicalStatus'] = m._coding(m.CLINICAL_SYSTEM, 'resolved')
        self.load()
        self.assertFalse(any(b.label == 'Preview Resolution' for b in self.app.button))
        self.resource['clinicalStatus'] = m._coding(m.CLINICAL_SYSTEM, 'active')
        self.resource['meta'] = {}
        self.click('Load Condition')
        self.assertTrue(self.app.error)
        self.f['update_condition_clinical_status'].assert_not_called()

    def test_resolution_failure_requires_reload(self):
        self.load()
        self.click('Preview Resolution')
        self.f['update_condition_clinical_status'].side_effect = RuntimeError('PRIVATE_SENTINEL')
        self.click('Confirm Resolve Condition')
        self.assertNotIn('condition_loaded', self.app.session_state.filtered_state)
        self.assertNotIn('PRIVATE_SENTINEL', str([e.value for e in self.app.error]))
        self.app.run()
        self.assertEqual(self.f['update_condition_clinical_status'].call_count, 1)

    def test_empty_and_failed_reads(self):
        self.f['search_conditions'].return_value = {'entry': []}
        self.click('Refresh Conditions and Participants')
        self.assertFalse(self.app.dataframe)
        self.f['get_condition'].side_effect = RuntimeError('PRIVATE_SENTINEL')
        self.load()
        self.assertNotIn('PRIVATE_SENTINEL', str([e.value for e in self.app.error]))
        self.f['search_conditions'].side_effect = RuntimeError('PRIVATE_SENTINEL')
        self.click('Refresh Conditions and Participants')
        self.assertNotIn('PRIVATE_SENTINEL', str([e.value for e in self.app.error]))


if __name__ == '__main__':
    unittest.main()
