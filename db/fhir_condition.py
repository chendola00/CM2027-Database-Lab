"""Project-scoped synthetic I10 Conditions. No write retries or redirects.

Retain a caller-generated diagnosis identifier for recovery after uncertain
creation. The default UUID is generated once per call, not across calls.
"""

import re
from copy import deepcopy
from datetime import datetime, timezone
from urllib.parse import quote, urlencode
from uuid import uuid4

import requests

from db.fhir_connection import FHIR_BASE_URL
from db.fhir_patient import get_patient
from db.fhir_practitioner import get_practitioner
from db.fhir_project import PROJECT_TAG_SYSTEM, PROJECT_TAG_CODE, has_project_tag


ICD10 = 'http://hl7.org/fhir/sid/icd-10'
CLINICAL_SYSTEM = 'http://terminology.hl7.org/CodeSystem/condition-clinical'
VERIFICATION_SYSTEM = 'http://terminology.hl7.org/CodeSystem/condition-ver-status'
IDENTIFIER_SYSTEM = f'urn:kth:cm2027:lab3:diagnosis:{PROJECT_TAG_CODE}'


def _id(value):
    if not isinstance(value, str) or not re.fullmatch(r'[A-Za-z0-9.-]{1,64}', value):
        raise ValueError('FHIR ID must contain 1–64 letters, digits, hyphens, or periods.')
    return value


def _datetime(value):
    try:
        if not isinstance(value, datetime) or value.utcoffset() is None:
            raise ValueError()
        return value.astimezone(timezone.utc).isoformat()
    except (ValueError, TypeError, OverflowError):
        raise ValueError('Recorded date must be a timezone-aware datetime.') from None


def _recorded(resource):
    value = resource.get('recordedDate')
    try:
        if not isinstance(value, str) or not re.fullmatch(
            r'[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(?:\.[0-9]+)?(?:Z|[+-][0-9]{2}:[0-9]{2})', value
        ):
            raise ValueError()
        return _datetime(datetime.fromisoformat(value.replace('Z', '+00:00')))
    except (ValueError, TypeError, OverflowError):
        raise RuntimeError('Invalid Condition recorded date.') from None


def _coding(system, code, display=None):
    item = {'system': system, 'code': code}
    if display:
        item['display'] = display
    return {'coding': [item]}


def _code(concept, system, permitted):
    if not isinstance(concept, dict) or not isinstance(concept.get('coding'), list):
        raise RuntimeError('Invalid Condition coding.')
    matches = []
    for item in concept['coding']:
        if not isinstance(item, dict):
            raise RuntimeError('Invalid Condition coding.')
        if item.get('system') == system:
            if not isinstance(item.get('code'), str) or item['code'] not in permitted:
                raise RuntimeError('Unsupported Condition coding.')
            matches.append(item['code'])
    if len(matches) != 1:
        raise RuntimeError('Missing or ambiguous Condition coding.')
    return matches[0]


def _reference(value, kind):
    if not isinstance(value, dict) or not isinstance(value.get('reference'), str):
        raise RuntimeError('Malformed Condition participant reference.')
    prefix = kind + '/'
    if not value['reference'].startswith(prefix):
        raise RuntimeError('Unsupported Condition participant reference.')
    try:
        return _id(value['reference'][len(prefix):])
    except ValueError:
        raise RuntimeError('Malformed Condition participant reference.') from None


def _validate(resource, condition_id=None):
    if not isinstance(resource, dict) or resource.get('resourceType') != 'Condition' or not has_project_tag(resource):
        raise RuntimeError('Invalid Condition type or project tag.')
    try:
        _id(resource.get('id'))
    except ValueError:
        raise RuntimeError('Invalid Condition identity.') from None
    if condition_id is not None and resource['id'] != condition_id:
        raise RuntimeError('Condition identity does not match the requested resource.')
    _code(resource.get('code'), ICD10, {'I10'})
    status = _code(resource.get('clinicalStatus'), CLINICAL_SYSTEM, {'active', 'resolved'})
    _code(resource.get('verificationStatus'), VERIFICATION_SYSTEM, {'confirmed'})
    patient_id = _reference(resource.get('subject'), 'Patient')
    practitioner_id = _reference(resource.get('recorder'), 'Practitioner')
    recorded = _recorded(resource)
    identifiers = resource.get('identifier')
    if not isinstance(identifiers, list) or any(not isinstance(item, dict) for item in identifiers):
        raise RuntimeError('Invalid Condition identifiers.')
    project_ids = [item for item in identifiers if item.get('system') == IDENTIFIER_SYSTEM]
    if len(project_ids) != 1 or not isinstance(project_ids[0].get('value'), str) or not re.fullmatch(r'[A-Za-z0-9._-]{1,128}', project_ids[0]['value']):
        raise RuntimeError('Missing or ambiguous project diagnosis identifier.')
    # An active condition with abatement would violate the R4 status invariant.
    if status == 'active' and any(key.startswith('abatement') for key in resource):
        raise RuntimeError('Active Condition has incompatible abatement information.')
    return status, patient_id, practitioner_id, recorded, project_ids[0]['value']


def _participants(patient_id, practitioner_id):
    for kind, identity, lookup in (('Patient', patient_id, get_patient), ('Practitioner', practitioner_id, get_practitioner)):
        _id(identity)
        resource = lookup(identity)
        if not isinstance(resource, dict) or resource.get('resourceType') != kind or resource.get('id') != identity or not has_project_tag(resource):
            raise RuntimeError('Condition participant identity or project tag could not be verified.')


def _request(method, path, params=None, body=None, headers=None):
    suffix = ' The write may already have succeeded; check before retrying.' if method != 'GET' else ''
    request_headers = {'Accept': 'application/fhir+json'}
    if method != 'GET':
        request_headers.update({'Content-Type': 'application/fhir+json', 'Prefer': 'return=representation'})
    request_headers.update(headers or {})
    try:
        url = f"{FHIR_BASE_URL.rstrip('/')}/{path}"
        kwargs = {'headers': request_headers, 'timeout': 15, 'allow_redirects': False}
        if method == 'GET':
            response = requests.get(url, params=params, **kwargs)
        elif method == 'POST':
            response = requests.post(url, json=body, **kwargs)
        else:
            response = requests.put(url, json=body, **kwargs)
        response.raise_for_status()
    except requests.exceptions.Timeout:
        raise RuntimeError('FHIR Condition request timed out.' + suffix) from None
    except requests.exceptions.ConnectionError:
        raise RuntimeError('FHIR Condition connection failed.' + suffix) from None
    except requests.exceptions.HTTPError as error:
        status = error.response.status_code
        if status in (409, 412):
            raise RuntimeError(f'FHIR Condition conflict (HTTP {status}); reload and review before retrying.') from None
        raise RuntimeError(f'FHIR Condition request failed with HTTP {status}.' + suffix) from None
    except requests.exceptions.RequestException:
        raise RuntimeError('FHIR Condition request failed.' + suffix) from None
    if response.status_code not in ((200, 201) if method == 'POST' else (200,)):
        raise RuntimeError('Unexpected Condition response status; redirects are refused.' + suffix)
    try:
        resource = response.json()
    except ValueError:
        raise RuntimeError('FHIR Condition response contained invalid JSON.' + suffix) from None
    if not isinstance(resource, dict):
        raise RuntimeError('FHIR Condition response was not an object.' + suffix)
    return resource


def get_condition(condition_id):
    _id(condition_id)
    resource = _request('GET', f"Condition/{quote(condition_id, safe='')}")
    _validate(resource, condition_id)
    return resource


def search_conditions(count=20):
    """Return one project search page only; reject foreign/unsupported entries.

    Server total and next links are preserved without claiming full pagination.
    """
    if type(count) is not int or count < 1:
        raise ValueError('Condition search count must be a positive integer.')
    bundle = _request('GET', 'Condition', params={'_tag': f'{PROJECT_TAG_SYSTEM}|{PROJECT_TAG_CODE}', '_count': count})
    if bundle.get('resourceType') != 'Bundle' or bundle.get('type') != 'searchset' or not isinstance(bundle.get('entry', []), list):
        raise RuntimeError('Malformed Condition search Bundle.')
    for entry in bundle.get('entry', []):
        if not isinstance(entry, dict):
            raise RuntimeError('Malformed Condition search entry.')
        _validate(entry.get('resource'))
    return bundle


def create_hypertension_condition(patient_id, practitioner_id, recorded_datetime, diagnosis_identifier=None):
    _id(patient_id)
    _id(practitioner_id)
    recorded = _datetime(recorded_datetime)
    identifier = str(uuid4()) if diagnosis_identifier is None else diagnosis_identifier
    if not isinstance(identifier, str) or not re.fullmatch(r'[A-Za-z0-9._-]{1,128}', identifier):
        raise ValueError('Diagnosis identifier must be a nonempty synthetic token (maximum 128 characters).')
    _participants(patient_id, practitioner_id)
    body = {
        'resourceType': 'Condition',
        'code': _coding(ICD10, 'I10', 'Essential (primary) hypertension'),
        'clinicalStatus': _coding(CLINICAL_SYSTEM, 'active'),
        'verificationStatus': _coding(VERIFICATION_SYSTEM, 'confirmed'),
        'subject': {'reference': f'Patient/{patient_id}'},
        'recorder': {'reference': f'Practitioner/{practitioner_id}'},
        'recordedDate': recorded,
        'meta': {'tag': [{'system': PROJECT_TAG_SYSTEM, 'code': PROJECT_TAG_CODE}]},
        'identifier': [{'system': IDENTIFIER_SYSTEM, 'value': identifier}],
    }
    result = _request('POST', 'Condition', body=body, headers={
        'If-None-Exist': urlencode({'identifier': f'{IDENTIFIER_SYSTEM}|{identifier}'}),
    })
    try:
        if _validate(result) != ('active', patient_id, practitioner_id, recorded, identifier):
            raise RuntimeError()
    except RuntimeError:
        raise RuntimeError('Created or existing Condition failed diagnosis validation; check before retrying.') from None
    return result


def update_condition_clinical_status(condition_id, clinical_status, expected_version_id):
    """Allow only active -> resolved; preserve all fields except clinicalStatus."""
    _id(condition_id)
    _id(expected_version_id)
    if clinical_status != 'resolved':
        raise ValueError('Only the explicit active to resolved transition is supported.')
    current = get_condition(condition_id)
    status, patient_id, practitioner_id, _, _ = _validate(current, condition_id)
    if status != 'active':
        raise RuntimeError('Only an active Condition can be resolved.')
    version = current['meta'].get('versionId')
    if not isinstance(version, str) or version != expected_version_id:
        raise RuntimeError('Condition preview is stale or version unavailable; reload before updating.')
    _id(version)
    _participants(patient_id, practitioner_id)
    body = deepcopy(current)
    # Keep status element extensions while removing stale text/alternate coding.
    body['clinicalStatus'] = {key: deepcopy(value) for key, value in current['clinicalStatus'].items() if key not in ('coding', 'text')}
    body['clinicalStatus'].update(_coding(CLINICAL_SYSTEM, 'resolved'))
    result = _request('PUT', f"Condition/{quote(condition_id, safe='')}", body=body,
                      headers={'If-Match': f'W/"{version}"'})
    try:
        if _validate(result, condition_id)[0] != 'resolved':
            raise RuntimeError()
        # Server-managed meta may change, but existing project tags must survive.
        for key, value in current.items():
            if key not in ('clinicalStatus', 'meta') and result.get(key) != value:
                raise RuntimeError()
        if result['meta'].get('tag') != current['meta'].get('tag'):
            raise RuntimeError()
    except RuntimeError:
        raise RuntimeError('Updated Condition failed validation; the write may have succeeded, check before retrying.') from None
    return result
