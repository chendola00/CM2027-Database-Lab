from datetime import datetime, time, timezone
from uuid import uuid4
from zoneinfo import ZoneInfo

import streamlit as st

from db.fhir_condition import (
    search_conditions, get_condition, create_hypertension_condition,
    update_condition_clinical_status, IDENTIFIER_SYSTEM,
    ICD10, CLINICAL_SYSTEM, VERIFICATION_SYSTEM,
)
from db.fhir_patient import search_patients
from db.fhir_practitioner import search_practitioners


LOCAL = ZoneInfo('Europe/Stockholm')
DIAGNOSIS = 'Essential (primary) hypertension'


def recording_time(day, clock):
    if day is None or clock is None:
        raise ValueError('Choose a recording date and time.')
    naive = datetime.combine(day, clock).replace(tzinfo=None)
    candidates = set()
    for fold in (0, 1):
        utc = naive.replace(tzinfo=LOCAL, fold=fold).astimezone(timezone.utc)
        if utc.astimezone(LOCAL).replace(tzinfo=None) == naive:
            candidates.add(utc)
    if len(candidates) != 1:
        raise ValueError('This local time is ambiguous or nonexistent due to daylight saving. Choose another time.')
    return candidates.pop()


def readable(value):
    if isinstance(value, str):
        value = datetime.fromisoformat(value.replace('Z', '+00:00'))
    local = value.astimezone(LOCAL)
    return local.strftime('%Y-%m-%d'), local.strftime('%H:%M')


def code(resource, field, system):
    return next(item['code'] for item in resource[field]['coding'] if item.get('system') == system)


def show_condition(resource):
    day, clock = readable(resource['recordedDate'])
    st.write('**Condition ID:**', resource['id'])
    st.write('**Patient:**', resource['subject']['reference'])
    st.write('**Recorder:**', resource['recorder']['reference'])
    st.write('**Diagnosis:**', f'I10 — {DIAGNOSIS}')
    st.write('**Clinical status:**', code(resource, 'clinicalStatus', CLINICAL_SYSTEM))
    st.write('**Verification status:**', code(resource, 'verificationStatus', VERIFICATION_SYSTEM))
    st.write('**Recorded:**', f'{day}, {clock}')
    st.write('**Version:**', resource.get('meta', {}).get('versionId', 'Unavailable'))


def clear_create():
    st.session_state.pop('condition_create_preview', None)


def clear_resolution():
    st.session_state.pop('condition_loaded', None)
    st.session_state.pop('condition_resolve_preview', None)


def cached(key, loader):
    if key not in st.session_state:
        try:
            st.session_state[key] = loader()
        except (ValueError, RuntimeError):
            st.session_state[key] = None
    if st.session_state[key] is None:
        st.error('Could not load project resources. Refresh to retry.')
    return st.session_state[key] or {}


st.title('FHIR Conditions (Diagnosis)')
st.caption('All recorded times are shown in Europe/Stockholm local time.')
st.warning('Shared KTH HAPI FHIR server: use only your own synthetic project resources. Tags are not access control. Writes require explicit confirmation.')
st.warning('Synthetic demo data only: this is not a real medical diagnosis and is not inferred from heart-rate observations.')
if st.button('Refresh Conditions and Participants'):
    for key in ('condition_list', 'condition_patients', 'condition_practitioners'):
        st.session_state.pop(key, None)
list_container = st.container()
patients = cached('condition_patients', search_patients)
practitioners = cached('condition_practitioners', search_practitioners)
patient_ids = [e['resource']['id'] for e in patients.get('entry', [])]
practitioner_ids = [e['resource']['id'] for e in practitioners.get('entry', [])]

st.subheader('Create Synthetic Diagnosis')
st.write('**Fixed diagnosis:**', f'ICD-10 I10 — {DIAGNOSIS}')
st.caption('Participant selectors show project IDs from one search page. Previewing does not write.')
patient = st.selectbox('Patient FHIR ID', [None] + patient_ids, key='condition_patient', on_change=clear_create)
practitioner = st.selectbox('Recorder Practitioner FHIR ID', [None] + practitioner_ids, key='condition_practitioner', on_change=clear_create)
day = st.date_input('Recording date', value=datetime.now(LOCAL).date(), key='condition_date', on_change=clear_create)
clock = st.time_input('Recording time', value=time(10), key='condition_time', on_change=clear_create)
pending = st.session_state.get('condition_pending_attempt')
if st.button('Preview Diagnosis', disabled=pending is not None):
    clear_create()
    try:
        if patient not in patient_ids or practitioner not in practitioner_ids:
            raise ValueError('Explicitly select both project participants.')
        moment = recording_time(day, clock)
        st.session_state['condition_create_preview'] = {
            'patient': patient, 'practitioner': practitioner, 'moment': moment, 'token': str(uuid4()),
        }
    except ValueError as error:
        st.error(str(error))
preview = st.session_state.get('condition_create_preview')
if preview and pending is None:
    preview_day, preview_clock = readable(preview['moment'])
    st.write('**Preview Patient:**', f"Patient/{preview['patient']}")
    st.write('**Preview Recorder:**', f"Practitioner/{preview['practitioner']}")
    st.write('**Preview diagnosis:**', f'I10 — {DIAGNOSIS}')
    st.write('**Preview statuses:**', 'active / confirmed')
    st.write('**Preview recorded:**', f'{preview_day}, {preview_clock}')
    if st.button('Confirm Create Condition'):
        st.session_state['condition_pending_attempt'] = dict(preview)
        clear_create()
        try:
            created = create_hypertension_condition(
                preview['patient'], preview['practitioner'], preview['moment'], diagnosis_identifier=preview['token'],
            )
            st.session_state.pop('condition_pending_attempt', None)
            st.session_state.pop('condition_list', None)
            st.success(f"Condition confirmed. ID: {created['id']}")
        except (ValueError, RuntimeError):
            st.error('Creation failed or its outcome is uncertain. The identifier is retained; GET-only verification is required before any new attempt.')

pending = st.session_state.get('condition_pending_attempt')
if pending:
    st.warning('A creation attempt is unresolved. Editing or refreshing does not reset its identifier. Do not blindly retry.')
    recovery_id = st.text_input('Condition ID for GET-only verification', key='condition_recovery_id')
    if st.button('Verify Existing Condition (GET only)'):
        try:
            existing = get_condition(recovery_id)
            if not any(i.get('system') == IDENTIFIER_SYSTEM and i.get('value') == pending['token'] for i in existing.get('identifier', [])):
                raise ValueError()
            st.session_state.pop('condition_pending_attempt', None)
            st.session_state.pop('condition_list', None)
            st.success(f"Existing creation verified. ID: {existing['id']}. A fresh diagnosis can now be prepared.")
        except (ValueError, RuntimeError):
            st.error('Could not verify this Condition as the pending creation. The identifier remains retained and new attempts stay blocked.')
    st.caption('If the ID is unknown, review the project list or investigate by identifier outside this page. No automatic retry is provided.')

st.divider()
st.subheader('Resolve Condition')
condition_id = st.text_input('Exact Condition FHIR ID', key='condition_id', on_change=clear_resolution)
if st.button('Load Condition'):
    clear_resolution()
    try:
        loaded = get_condition(condition_id)
        st.session_state['condition_loaded'] = loaded
    except (ValueError, RuntimeError):
        st.error('Could not load a supported project Condition.')
loaded = st.session_state.get('condition_loaded')
if loaded and loaded['id'] == condition_id:
    show_condition(loaded)
    version = loaded.get('meta', {}).get('versionId')
    if code(loaded, 'clinicalStatus', CLINICAL_SYSTEM) != 'active':
        st.info('Only active Conditions can be resolved. No update is available.')
    elif not isinstance(version, str) or not version:
        st.error('A usable version is required. Reload before resolving.')
    else:
        if st.button('Preview Resolution'):
            st.session_state['condition_resolve_preview'] = {'id': loaded['id'], 'version': version}
        resolution = st.session_state.get('condition_resolve_preview')
        if resolution and resolution == {'id': loaded['id'], 'version': version}:
            st.write('**Proposed transition:**', 'active → resolved')
            st.caption('Diagnosis, verification status, participants, and recorded date remain unchanged.')
            if st.button('Confirm Resolve Condition'):
                clear_resolution()
                try:
                    updated = update_condition_clinical_status(loaded['id'], 'resolved', version)
                    st.session_state.pop('condition_list', None)
                    st.success(f"Condition resolved. ID: {updated['id']}")
                except (ValueError, RuntimeError):
                    st.error('Resolution failed or its outcome is uncertain. Reload and review before any further action.')

with list_container:
    st.subheader('Condition List')
    st.caption('First search page only (up to 20 project Conditions); not all server results may be loaded.')
    bundle = cached('condition_list', search_conditions)
    rows = []
    for entry in bundle.get('entry', []):
        resource = entry['resource']
        date_text, time_text = readable(resource['recordedDate'])
        rows.append({
            'Condition ID': resource['id'], 'Patient': resource['subject']['reference'],
            'Recorder (Practitioner)': resource['recorder']['reference'],
            'ICD-10 Code': code(resource, 'code', ICD10), 'Diagnosis': DIAGNOSIS,
            'Clinical Status': code(resource, 'clinicalStatus', CLINICAL_SYSTEM),
            'Verification Status': code(resource, 'verificationStatus', VERIFICATION_SYSTEM),
            'Recorded Date': date_text, 'Recorded Time': time_text,
        })
    if rows:
        st.dataframe(rows, use_container_width=True, hide_index=True)
    else:
        st.info('No Conditions in the loaded page.')
