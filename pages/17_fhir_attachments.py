import base64
from datetime import datetime
from uuid import uuid4
from zoneinfo import ZoneInfo

import streamlit as st

from db.fhir_document_reference import (
    search_document_references, get_document_reference, download_document_reference,
    create_document_reference, IDENTIFIER_SYSTEM, MAX_SIZE, _filename, _file,
)
from db.fhir_patient import search_patients
from db.fhir_practitioner import search_practitioners
from db.fhir_observation import search_observations, get_observation

LOCAL = ZoneInfo('Europe/Stockholm')


def readable(value):
    if isinstance(value, str):
        value = datetime.fromisoformat(value.replace('Z', '+00:00'))
    return value.astimezone(LOCAL).strftime('%Y-%m-%d, %H:%M')


def clear_preview():
    st.session_state.pop('attachment_preview', None)


def clear_download():
    st.session_state.pop('attachment_download', None)


def cached(key, loader):
    if key not in st.session_state:
        try:
            st.session_state[key] = loader()
        except (ValueError, RuntimeError):
            st.session_state[key] = None
    if st.session_state[key] is None:
        st.error('Could not load project resources. Refresh to retry.')
    return st.session_state[key] or {}


def related(resource):
    return ', '.join(item['reference'] for item in resource.get('context', {}).get('related', [])) or 'Not assigned'


def metadata(resource, mime, filename, size):
    st.write('**Filename:**', filename)
    st.write('**MIME type:**', mime)
    st.write('**Size (bytes):**', size)
    st.write('**Patient:**', resource['subject']['reference'])
    st.write('**Practitioner:**', resource['author'][0]['reference'])
    st.write('**Observation:**', related(resource))
    st.write('**Recorded (Stockholm):**', readable(resource['date']))


st.title('FHIR Attachments')
st.caption('All recorded times are shown in Europe/Stockholm local time.')
st.warning('Synthetic documents only on the shared KTH HAPI FHIR server. Tags are not authorization. Do not upload real patient information. File signatures are not malware scanning.')
if st.button('Refresh Attachments and Participants'):
    for key in ('attachment_list', 'attachment_patients', 'attachment_practitioners', 'attachment_observations'):
        st.session_state.pop(key, None)
list_container = st.container()
patients = cached('attachment_patients', search_patients)
practitioners = cached('attachment_practitioners', search_practitioners)
observations = cached('attachment_observations', search_observations)
patient_ids = [e['resource']['id'] for e in patients.get('entry', [])]
practitioner_ids = [e['resource']['id'] for e in practitioners.get('entry', [])]

st.subheader('Upload Synthetic Attachment')
patient = st.selectbox('Patient FHIR ID', [None] + patient_ids, key='attachment_patient', on_change=clear_preview)
practitioner = st.selectbox('Practitioner FHIR ID', [None] + practitioner_ids, key='attachment_practitioner', on_change=clear_preview)
observation_ids = [e['resource']['id'] for e in observations.get('entry', [])
                   if e['resource'].get('subject', {}).get('reference') == f'Patient/{patient}']
observation = st.selectbox('Observation FHIR ID (optional)', [None] + observation_ids, key='attachment_observation', on_change=clear_preview)
uploaded = st.file_uploader('Synthetic PDF or image (maximum 1 MiB)', type=['pdf', 'png', 'jpg', 'jpeg'], key='attachment_file', on_change=clear_preview)
st.caption('Selectors show one project search page. Uploads retain an automatic timezone-aware recording time; no local DST time is guessed.')
pending = st.session_state.get('attachment_pending')
if st.button('Preview Upload', disabled=pending is not None):
    clear_preview()
    try:
        if patient not in patient_ids or practitioner not in practitioner_ids:
            raise ValueError('Explicitly select both project participants.')
        if uploaded is None:
            raise ValueError('Select a synthetic PDF, PNG, or JPEG file.')
        if uploaded.size > MAX_SIZE:
            raise ValueError('The original file must not exceed 1 MiB.')
        filename = _filename(uploaded.name)
        data = uploaded.getvalue()
        _file(uploaded.type, data)
        if observation is not None:
            if observation not in observation_ids:
                raise ValueError('Select an Observation belonging to the selected Patient.')
            verified = get_observation(observation)
            if verified['id'] != observation or verified['subject']['reference'] != f'Patient/{patient}':
                raise ValueError('Observation does not match the selected Patient.')
        st.session_state['attachment_preview'] = {
            'patient': patient, 'practitioner': practitioner, 'observation': observation,
            'filename': filename, 'mime': uploaded.type, 'data': data,
            'token': str(uuid4()), 'recorded': datetime.now(LOCAL),
        }
    except (ValueError, RuntimeError):
        st.error('Upload preview failed. Check project selections, Observation ownership, safe filename, supported MIME/signature, and the nonempty 1 MiB size limit.')
preview = st.session_state.get('attachment_preview')
if preview and pending is None:
    st.write('**Filename:**', preview['filename'])
    st.write('**MIME type:**', preview['mime'])
    st.write('**Size (bytes):**', len(preview['data']))
    st.write('**Patient:**', f"Patient/{preview['patient']}")
    st.write('**Practitioner:**', f"Practitioner/{preview['practitioner']}")
    st.write('**Observation:**', f"Observation/{preview['observation']}" if preview['observation'] else 'Not assigned')
    st.write('**Recorded (Stockholm):**', readable(preview['recorded']))
    if st.button('Confirm Upload'):
        st.session_state['attachment_pending'] = dict(preview)
        clear_preview()
        try:
            created = create_document_reference(
                preview['patient'], preview['practitioner'], preview['filename'], preview['mime'], preview['data'],
                observation_id=preview['observation'], document_identifier=preview['token'], recorded_datetime=preview['recorded'],
            )
            st.session_state.pop('attachment_pending', None)
            st.session_state.pop('attachment_list', None)
            st.success(f"DocumentReference confirmed. ID: {created['id']}")
        except (ValueError, RuntimeError):
            st.error('Upload failed or its outcome is uncertain. Identifier, timestamp, and bytes are retained. New uploads are blocked pending GET-only verification.')

pending = st.session_state.get('attachment_pending')
if pending:
    st.warning('Unresolved upload: editing inputs or refreshing will not discard its identity. Do not blindly retry.')
    recovery_id = st.text_input('DocumentReference ID for GET-only recovery', key='attachment_recovery_id')
    if st.button('Verify Pending Upload (GET only)'):
        try:
            resource = get_document_reference(recovery_id)
            data, mime, filename = download_document_reference(recovery_id)
            expected_related = f"Observation/{pending['observation']}" if pending['observation'] else 'Not assigned'
            if (not any(i.get('system') == IDENTIFIER_SYSTEM and i.get('value') == pending['token'] for i in resource['identifier'])
                or data != pending['data'] or mime != pending['mime'] or filename != pending['filename']
                or resource['subject']['reference'] != f"Patient/{pending['patient']}"
                or resource['author'][0]['reference'] != f"Practitioner/{pending['practitioner']}"
                or related(resource) != expected_related
                or datetime.fromisoformat(resource['date'].replace('Z', '+00:00')) != pending['recorded']
                or base64.b64decode(resource['content'][0]['attachment']['data'], validate=True) != data):
                raise ValueError()
            st.session_state.pop('attachment_pending', None)
            st.session_state.pop('attachment_list', None)
            st.success(f"Pending document verified. ID: {resource['id']}. A fresh upload can now be prepared.")
        except (ValueError, RuntimeError):
            st.error('Recovery did not verify the exact pending document. New uploads remain blocked; investigate before proceeding.')
    st.caption('If the ID is unknown, inspect the project list or investigate by identifier outside this page. This page never retries POST.')

st.divider()
st.subheader('Download Attachment')
document_id = st.text_input('Exact DocumentReference FHIR ID', key='attachment_download_id', on_change=clear_download)
if st.button('Load Document'):
    clear_download()
    try:
        resource = get_document_reference(document_id)
        data, mime, filename = download_document_reference(document_id)
        attachment = resource['content'][0]['attachment']
        if (base64.b64decode(attachment['data'], validate=True) != data or attachment['size'] != len(data)
            or attachment['contentType'] != mime or attachment['title'] != filename):
            raise ValueError()
        st.session_state['attachment_download'] = {'id': document_id, 'resource': resource, 'data': data, 'mime': mime, 'filename': filename}
    except (ValueError, RuntimeError):
        st.error('Could not load a validated project inline document. No external attachment URLs are fetched.')
download = st.session_state.get('attachment_download')
if download and download['id'] == document_id:
    metadata(download['resource'], download['mime'], download['filename'], len(download['data']))
    st.download_button('Download Validated Attachment', data=download['data'], file_name=download['filename'], mime=download['mime'])

with list_container:
    st.subheader('Attachment List')
    st.caption('First search page only (maximum 20 project documents). Inline content is validated but never displayed here.')
    bundle = cached('attachment_list', search_document_references)
    rows = []
    for entry in bundle.get('entry', []):
        resource = entry['resource']
        attachment = resource['content'][0]['attachment']
        rows.append({'DocumentReference ID': resource['id'], 'Patient': resource['subject']['reference'],
                     'Practitioner': resource['author'][0]['reference'], 'Observation': related(resource),
                     'Filename': attachment['title'], 'MIME type': attachment['contentType'], 'Size (bytes)': attachment['size'],
                     'Status': resource['status'], 'Recorded (Stockholm)': readable(resource['date'])})
    if rows:
        st.dataframe(rows, use_container_width=True, hide_index=True)
    else:
        st.info('No documents in the loaded page.')
