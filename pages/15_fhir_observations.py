from datetime import datetime, time, timezone
from uuid import uuid4
from zoneinfo import ZoneInfo
import math

import streamlit as st

from db.fhir_observation import (
    search_observations, get_observation, create_heart_rate_observation,
    update_heart_rate_observation, IDENTIFIER_SYSTEM,
)
from db.fhir_patient import search_patients
from db.fhir_practitioner import search_practitioners


LOCAL = ZoneInfo('Europe/Stockholm')


def measurement(day, clock, value):
    if day is None or clock is None or type(value) not in (int, float) or not math.isfinite(value) or value <= 0:
        raise ValueError('Choose a measurement date, time, and finite positive heart rate.')
    naive = datetime.combine(day, clock).replace(tzinfo=None)
    candidates = set()
    for fold in (0, 1):
        candidate = naive.replace(tzinfo=LOCAL, fold=fold).astimezone(timezone.utc)
        if candidate.astimezone(LOCAL).replace(tzinfo=None) == naive:
            candidates.add(candidate)
    if len(candidates) != 1:
        raise ValueError('This local time is ambiguous or nonexistent due to daylight saving. Choose another time.')
    return candidates.pop()


def readable(moment):
    if isinstance(moment, str):
        moment = datetime.fromisoformat(moment.replace('Z', '+00:00'))
    local = moment.astimezone(LOCAL)
    return local.strftime('%Y-%m-%d'), local.strftime('%H:%M')


def show_measurement(moment, value):
    day, clock = readable(moment)
    st.write('**Measurement:**', f'{day}, {clock}; {value:g} bpm')


def clear_create():
    st.session_state.pop('obs_create_preview', None)


def clear_correction():
    for key in ('obs_loaded', 'obs_correction_preview', 'obs_edit_date', 'obs_edit_time', 'obs_edit_value'):
        st.session_state.pop(key, None)


def clear_correction_preview():
    st.session_state.pop('obs_correction_preview', None)


def cached(key, loader):
    if key not in st.session_state:
        try:
            st.session_state[key] = loader()
        except (ValueError, RuntimeError):
            st.session_state[key] = None
    if st.session_state[key] is None:
        st.error('Could not load project resources. Refresh to retry.')
    return st.session_state[key] or {}


st.title('FHIR Heart Rate Observations')
st.caption('All measurement times are shown in Europe/Stockholm local time.')
st.warning('Shared KTH HAPI FHIR server: use only your own synthetic project resources. Tags are not access control. Writes require explicit confirmation.')
if st.button('Refresh Observations and Participants'):
    for key in ('obs_list', 'obs_patients', 'obs_practitioners'):
        st.session_state.pop(key, None)
list_container = st.container()
patients = cached('obs_patients', search_patients)
practitioners = cached('obs_practitioners', search_practitioners)
patient_ids = [e['resource']['id'] for e in patients.get('entry', [])]
practitioner_ids = [e['resource']['id'] for e in practitioners.get('entry', [])]

st.subheader('Create Heart Rate Observation')
st.caption('Participant selectors contain project IDs from one search page. Previewing never writes.')
# Inputs outside forms invalidate previews immediately on the next rerun.
patient = st.selectbox('Patient FHIR ID', [None] + patient_ids, key='obs_patient', on_change=clear_create)
practitioner = st.selectbox('Practitioner FHIR ID', [None] + practitioner_ids, key='obs_practitioner', on_change=clear_create)
day = st.date_input('Measurement date', value=datetime.now(LOCAL).date(), key='obs_date', on_change=clear_create)
clock = st.time_input('Measurement time', value=time(10), key='obs_time', on_change=clear_create)
value = st.number_input('Heart rate (bpm)', value=72.0, key='obs_value', on_change=clear_create)
pending = st.session_state.get('obs_pending_attempt')
if st.button('Preview Measurement', disabled=pending is not None):
    clear_create()
    try:
        if patient not in patient_ids or practitioner not in practitioner_ids:
            raise ValueError('Explicitly select both project participants.')
        moment = measurement(day, clock, value)
        st.session_state['obs_create_preview'] = {
            'patient': patient, 'practitioner': practitioner, 'moment': moment,
            'value': value, 'token': str(uuid4()),
        }
    except ValueError as error:
        st.error(str(error))
preview = st.session_state.get('obs_create_preview')
if preview and pending is None:
    st.write('**Patient:**', f"Patient/{preview['patient']}")
    st.write('**Practitioner:**', f"Practitioner/{preview['practitioner']}")
    show_measurement(preview['moment'], preview['value'])
    if st.button('Confirm Create Observation'):
        st.session_state['obs_pending_attempt'] = dict(preview)
        clear_create()
        try:
            created = create_heart_rate_observation(
                preview['patient'], preview['practitioner'], preview['moment'], preview['value'],
                measurement_identifier=preview['token'],
            )
            st.session_state.pop('obs_pending_attempt', None)
            st.session_state.pop('obs_list', None)
            st.success(f"Observation confirmed. ID: {created['id']}")
        except (ValueError, RuntimeError):
            st.error('Creation failed or its outcome is uncertain. The identifier is retained; no retry is allowed until GET-only verification.')

pending = st.session_state.get('obs_pending_attempt')
if pending:
    st.warning('A creation attempt is unresolved. Refreshing or editing inputs does not reset its identifier. Do not blindly retry.')
    verify_id = st.text_input('Observation ID for GET-only verification', key='obs_recovery_id')
    if st.button('Verify Existing Observation (GET only)'):
        try:
            verified = get_observation(verify_id)
            if not any(i.get('system') == IDENTIFIER_SYSTEM and i.get('value') == pending['token'] for i in verified.get('identifier', [])):
                raise ValueError()
            st.session_state.pop('obs_pending_attempt', None)
            st.session_state.pop('obs_list', None)
            st.success(f"Existing creation verified. ID: {verified['id']}. A fresh measurement can now be prepared.")
        except (ValueError, RuntimeError):
            st.error('Could not verify this Observation as the pending creation. The identifier remains retained; no new attempt is permitted.')
    st.caption('If the ID is unknown, review the project list or investigate by identifier outside this page. No automatic retry is provided.')

st.divider()
st.subheader('Correct Heart Rate Observation')
st.caption('Corrections change status to amended. Only measurement date/time and heart rate can be corrected.')
observation_id = st.text_input('Exact Observation FHIR ID', key='obs_id', on_change=clear_correction)
if st.button('Load Observation'):
    clear_correction()
    try:
        loaded = get_observation(observation_id)
        version = loaded.get('meta', {}).get('versionId')
        if loaded['status'] not in ('final', 'amended') or not isinstance(version, str) or not version:
            raise ValueError()
        local = datetime.fromisoformat(loaded['effectiveDateTime'].replace('Z', '+00:00')).astimezone(LOCAL)
        st.session_state['obs_loaded'] = loaded
        st.session_state['obs_edit_date'] = local.date()
        st.session_state['obs_edit_time'] = local.time().replace(tzinfo=None)
        st.session_state['obs_edit_value'] = float(loaded['valueQuantity']['value'])
    except (ValueError, RuntimeError):
        st.error('Could not load a supported project Observation with a usable version.')
loaded = st.session_state.get('obs_loaded')
if loaded and loaded['id'] == observation_id:
    st.write('**Observation ID:**', loaded['id'])
    st.write('**Current status:**', loaded['status'])
    st.write('**Version:**', loaded['meta']['versionId'])
    st.write('**Patient:**', loaded['subject']['reference'])
    st.write('**Practitioner:**', loaded['performer'][0]['reference'])
    show_measurement(loaded['effectiveDateTime'], loaded['valueQuantity']['value'])
    edit_day = st.date_input('Corrected date', key='obs_edit_date', on_change=clear_correction_preview)
    edit_clock = st.time_input('Corrected time', key='obs_edit_time', on_change=clear_correction_preview)
    edit_value = st.number_input('Corrected heart rate (bpm)', key='obs_edit_value', on_change=clear_correction_preview)
    if st.button('Preview Correction'):
        clear_correction_preview()
        try:
            st.session_state['obs_correction_preview'] = {
                'moment': measurement(edit_day, edit_clock, edit_value), 'value': edit_value,
            }
        except ValueError as error:
            st.error(str(error))
    correction = st.session_state.get('obs_correction_preview')
    if correction:
        st.write('**Old value:**')
        show_measurement(loaded['effectiveDateTime'], loaded['valueQuantity']['value'])
        st.write('**Proposed value (amended):**')
        show_measurement(correction['moment'], correction['value'])
        if st.button('Confirm Correction'):
            # Remove write-capable state before the call, even if its outcome is uncertain.
            st.session_state.pop('obs_loaded', None)
            st.session_state.pop('obs_correction_preview', None)
            try:
                updated = update_heart_rate_observation(
                    loaded['id'], correction['moment'], correction['value'], loaded['meta']['versionId'],
                )
                st.session_state.pop('obs_list', None)
                st.success(f"Observation corrected to amended. ID: {updated['id']}")
            except (ValueError, RuntimeError):
                st.error('Correction failed or its outcome is uncertain. Reload and review before any further action.')

with list_container:
    st.subheader('Observation List')
    st.caption('First search page only (up to 20 project heart-rate Observations); not all server results may be loaded.')
    bundle = cached('obs_list', search_observations)
    rows = []
    for entry in bundle.get('entry', []):
        resource = entry['resource']
        date_text, time_text = readable(resource['effectiveDateTime'])
        rows.append({'Observation ID': resource['id'], 'Patient': resource['subject']['reference'],
                     'Practitioner': resource['performer'][0]['reference'], 'Date': date_text,
                     'Time': time_text, 'Heart Rate (bpm)': resource['valueQuantity']['value'], 'Status': resource['status']})
    if rows:
        st.dataframe(rows, use_container_width=True, hide_index=True)
    else:
        st.info('No heart-rate Observations in the loaded page.')
