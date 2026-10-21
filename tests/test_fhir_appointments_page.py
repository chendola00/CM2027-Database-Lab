import unittest
from datetime import date, time
from pathlib import Path
from unittest.mock import patch

from streamlit.testing.v1 import AppTest


PAGE = Path(__file__).resolve().parents[1] / 'pages/14_fhir_appointments.py'


class AppointmentPageTests(unittest.TestCase):
    def setUp(self):
        self.functions = {}
        for module, names in (
            ('db.fhir_appointment', ('search_appointments', 'get_appointment', 'create_appointment', 'update_appointment')),
            ('db.fhir_patient', ('search_patients',)),
            ('db.fhir_practitioner', ('search_practitioners',)),
        ):
            for name in names:
                p = patch(module + '.' + name)
                self.functions[name] = p.start()
                self.addCleanup(p.stop)
        self.functions['search_appointments'].return_value = {'entry': []}
        for name, identity in (('search_patients', 'patient-demo'), ('search_practitioners', 'doctor-demo')):
            self.functions[name].return_value = {'entry': [{'resource': {'id': identity}}]}
        self.functions['get_appointment'].return_value = {
            'id': 'appointment-demo', 'status': 'booked', 'meta': {'versionId': '2'},
            'start': '2026-10-23T08:00:00+00:00', 'end': '2026-10-23T08:30:00+00:00',
        }
        self.functions['create_appointment'].return_value = {'id': 'appointment-created'}
        self.functions['update_appointment'].return_value = {'id': 'appointment-demo'}
        self.app = AppTest.from_file(str(PAGE)).run()

    def click(self, text):
        next(button for button in self.app.button if button.label == text).click().run()
        self.assertFalse(self.app.exception)

    def booking_preview(self):
        self.app.selectbox[0].select('patient-demo')
        self.app.selectbox[1].select('doctor-demo')
        self.click('Preview Booking')

    def test_no_writes_on_load_and_required_selection(self):
        self.assertFalse(self.app.exception)
        self.functions['create_appointment'].assert_not_called()
        self.functions['update_appointment'].assert_not_called()
        self.click('Preview Booking')
        self.assertTrue(self.app.error)
        self.functions['create_appointment'].assert_not_called()

    def test_readable_list_stockholm_conversion_and_midnight(self):
        examples = [
            ('2026-10-23T08:30:00Z', '2026-10-23T09:00:00Z', '2026-10-23', '10:30 – 11:00'),
            ('2026-12-01T08:30:00Z', '2026-12-01T09:00:00Z', '2026-12-01', '09:30 – 10:00'),
            ('2026-10-23T21:30:00Z', '2026-10-23T22:30:00Z', '2026-10-23 – 2026-10-24', '23:30 – 00:30'),
            ('2026-03-29T00:45:00Z', '2026-03-29T01:15:00Z', '2026-03-29', '01:45 – 03:15'),
        ]
        self.functions['search_appointments'].return_value = {'entry': [
            {'resource': {'id': f'synthetic-{index}', 'status': 'booked', 'start': first,
                          'end': last, 'participant': []}}
            for index, (first, last, _, _) in enumerate(examples)
        ]}
        self.click('Refresh Appointments and Participants')
        table = self.app.dataframe[0].value
        self.assertNotIn('Start', table.columns)
        self.assertNotIn('End', table.columns)
        for index, (_, _, dates, times) in enumerate(examples):
            self.assertEqual(table.iloc[index]['Date'], dates)
            self.assertEqual(table.iloc[index]['Time'], times)
        self.assertIn('All appointment times are shown in Europe/Stockholm local time.',
                      [caption.value for caption in self.app.caption])

    def test_readable_create_loaded_and_reschedule_previews(self):
        self.app.selectbox[0].select('patient-demo')
        self.app.selectbox[1].select('doctor-demo')
        self.app.date_input[0].set_value(date(2026, 10, 23))
        self.app.time_input[0].set_value(time(10, 30))
        self.click('Preview Booking')
        text = '\n'.join(item.value for item in self.app.markdown)
        self.assertIn('2026-10-23, 10:30 – 11:00', text)
        self.app.text_input[0].set_value('appointment-demo')
        self.click('Preview / Load Appointment')
        self.click('Preview Reschedule')
        text = '\n'.join(item.value for item in self.app.markdown)
        self.assertIn('2026-10-23, 10:00 – 10:30', text)
        self.assertNotIn('2026-10-23T', text)
        self.functions['create_appointment'].assert_not_called()
        self.functions['update_appointment'].assert_not_called()

    def test_explicit_create_and_preview_cleared(self):
        self.booking_preview()
        self.functions['create_appointment'].assert_not_called()
        token = self.app.session_state['appt_create_preview']['token']
        self.app.run()
        self.assertEqual(self.app.session_state['appt_create_preview']['token'], token)
        self.click('Confirm Create Appointment')
        self.assertEqual(self.functions['create_appointment'].call_args.kwargs['booking_identifier'], token)
        self.assertEqual(len(self.app.success), 1)
        self.assertNotIn('appt_create_preview', self.app.session_state.filtered_state)

    def test_ambiguous_create_retains_token_and_blocks_retry(self):
        self.functions['create_appointment'].side_effect = RuntimeError('PRIVATE_SENTINEL')
        self.booking_preview()
        token = self.app.session_state['appt_create_preview']['token']
        self.click('Confirm Create Appointment')
        self.app.run()
        self.assertEqual(self.app.session_state['appt_create_preview']['token'], token)
        self.assertTrue(next(b for b in self.app.button if b.label == 'Confirm Create Appointment').disabled)
        self.click('Preview Booking')
        self.assertEqual(self.functions['create_appointment'].call_count, 1)
        self.assertNotIn('PRIVATE_SENTINEL', str([e.value for e in self.app.error]))

    def test_dst_rejection(self):
        self.app.selectbox[0].select('patient-demo')
        self.app.selectbox[1].select('doctor-demo')
        for day in (date(2026, 3, 29), date(2026, 10, 25)):
            self.app.date_input[0].set_value(day)
            self.app.time_input[0].set_value(time(2, 30))
            self.click('Preview Booking')
            self.assertIn('daylight saving', self.app.error[0].value)
        self.functions['create_appointment'].assert_not_called()

    def test_valid_dst_transition_uses_elapsed_duration(self):
        self.app.selectbox[0].select('patient-demo')
        self.app.selectbox[1].select('doctor-demo')
        self.app.date_input[0].set_value(date(2026, 3, 29))
        self.app.time_input[0].set_value(time(1, 45))
        self.click('Preview Booking')
        preview = self.app.session_state['appt_create_preview']
        self.assertEqual((preview['end'] - preview['start']).total_seconds(), 1800)
        self.assertFalse(self.app.error)

    def test_explicit_reschedule_version_and_id_invalidation(self):
        self.app.text_input[0].set_value('appointment-demo')
        self.click('Preview / Load Appointment')
        self.click('Preview Reschedule')
        self.functions['update_appointment'].assert_not_called()
        self.app.text_input[0].set_value('other').run()
        self.assertNotIn('appt_loaded', self.app.session_state.filtered_state)
        self.app.text_input[0].set_value('appointment-demo')
        self.click('Preview / Load Appointment')
        self.click('Preview Reschedule')
        self.click('Confirm Reschedule')
        self.assertEqual(self.functions['update_appointment'].call_args.args[3], '2')
        self.assertNotIn('appt_loaded', self.app.session_state.filtered_state)

    def test_non_booked_and_sanitized_update_error(self):
        self.app.text_input[0].set_value('appointment-demo')
        self.functions['get_appointment'].return_value['status'] = 'cancelled'
        self.click('Preview / Load Appointment')
        self.assertNotIn('appt_loaded', self.app.session_state.filtered_state)
        self.functions['get_appointment'].return_value['status'] = 'booked'
        self.click('Preview / Load Appointment')
        self.click('Preview Reschedule')
        self.functions['update_appointment'].side_effect = RuntimeError('PRIVATE_SENTINEL')
        self.click('Confirm Reschedule')
        self.assertNotIn('PRIVATE_SENTINEL', str([e.value for e in self.app.error]))


if __name__ == '__main__':
    unittest.main()
