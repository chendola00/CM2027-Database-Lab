"""Small synthetic inline documents. Signature checks are not malware scanning.

Search reads one page and decodes each attachment for validation (up to 1 MiB
per document). Retain caller identifiers across ambiguous creation outcomes.
"""
import base64
import binascii
import re
from datetime import datetime, timezone
from urllib.parse import quote, urlencode
from uuid import uuid4

import requests

from db.fhir_connection import FHIR_BASE_URL
from db.fhir_patient import get_patient
from db.fhir_practitioner import get_practitioner
from db.fhir_observation import get_observation
from db.fhir_project import PROJECT_TAG_SYSTEM, PROJECT_TAG_CODE, has_project_tag

MAX_SIZE = 1024 * 1024
IDENTIFIER_SYSTEM = f'urn:kth:cm2027:lab3:document:{PROJECT_TAG_CODE}'
MIME_EXTENSIONS = {'application/pdf': '.pdf', 'image/png': '.png', 'image/jpeg': '.jpg'}


def _id(value):
    if not isinstance(value, str) or not re.fullmatch(r'[A-Za-z0-9.-]{1,64}', value):
        raise ValueError('Invalid FHIR resource ID.')
    return value


def _filename(value):
    if (not isinstance(value, str) or not value.strip() or value.strip().startswith('.') or len(value) > 255
        or '/' in value or '\\' in value or '..' in value
        or any(ord(c) < 32 or ord(c) == 127 for c in value)):
        raise ValueError('Unsafe document filename; use a plain basename without paths.')
    cleaned = re.sub(r'[^A-Za-z0-9._ -]', '_', value.strip()).strip(' .')
    if not cleaned or cleaned.startswith('.') or cleaned.split('.')[0].upper() in {
        'CON', 'PRN', 'AUX', 'NUL', *[f'COM{i}' for i in range(1, 10)], *[f'LPT{i}' for i in range(1, 10)]
    }:
        raise ValueError('Unsafe document filename.')
    return cleaned


def _file(content_type, data):
    if not isinstance(content_type, str) or content_type not in MIME_EXTENSIONS:
        raise ValueError('Only PDF, PNG, and JPEG documents are supported.')
    if not isinstance(data, bytes) or not 1 <= len(data) <= MAX_SIZE:
        raise ValueError('Document must contain 1 byte to 1 MiB of binary data.')
    valid = (
        content_type == 'application/pdf' and data.startswith(b'%PDF-')
        or content_type == 'image/png' and data.startswith(b'\x89PNG\r\n\x1a\n')
        or content_type == 'image/jpeg' and data.startswith(b'\xff\xd8\xff')
    )
    if not valid:
        raise ValueError('Document signature does not match its MIME type.')
    return data


def _instant(value):
    try:
        if not isinstance(value, datetime) or value.utcoffset() is None:
            raise ValueError()
        return value.astimezone(timezone.utc).isoformat()
    except (ValueError, TypeError, OverflowError):
        raise ValueError('Document date must be a timezone-aware datetime.') from None


def _reference(value, kind):
    if not isinstance(value, dict) or not isinstance(value.get('reference'), str) or not re.fullmatch(rf'{kind}/[A-Za-z0-9.-]{{1,64}}', value['reference']):
        raise ValueError('Invalid document reference.')
    return value['reference']


def _validate(resource, document_id=None):
    try:
        if not isinstance(resource, dict) or resource.get('resourceType') != 'DocumentReference' or not has_project_tag(resource):
            raise ValueError()
        _id(resource.get('id'))
        if (document_id is not None and resource['id'] != document_id) or resource.get('status') != 'current':
            raise ValueError()
        subject = _reference(resource.get('subject'), 'Patient')
        authors = resource.get('author')
        if not isinstance(authors, list) or len(authors) != 1:
            raise ValueError()
        author = _reference(authors[0], 'Practitioner')
        date = resource.get('date')
        if not isinstance(date, str) or not re.fullmatch(r'[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(?:\.[0-9]+)?(?:Z|[+-][0-9]{2}:[0-9]{2})', date):
            raise ValueError()
        date = _instant(datetime.fromisoformat(date.replace('Z', '+00:00')))
        identifiers = resource.get('identifier')
        if not isinstance(identifiers, list) or any(not isinstance(i, dict) for i in identifiers):
            raise ValueError()
        project_ids = [i for i in identifiers if i.get('system') == IDENTIFIER_SYSTEM]
        if len(project_ids) != 1 or not isinstance(project_ids[0].get('value'), str) or not re.fullmatch(r'[A-Za-z0-9._-]{1,128}', project_ids[0]['value']):
            raise ValueError()
        content = resource.get('content')
        if not isinstance(content, list) or len(content) != 1 or not isinstance(content[0], dict):
            raise ValueError()
        attachment = content[0].get('attachment')
        if not isinstance(attachment, dict) or 'url' in attachment:
            raise ValueError()
        title = _filename(attachment.get('title'))
        if title != attachment['title']:
            raise ValueError()
        encoded = attachment.get('data')
        if not isinstance(encoded, str) or len(encoded) > 4 * ((MAX_SIZE + 2) // 3):
            raise ValueError()
        data = base64.b64decode(encoded, validate=True)
        if base64.b64encode(data).decode('ascii') != encoded:
            raise ValueError()
        _file(attachment.get('contentType'), data)
        if type(attachment.get('size')) is not int or attachment['size'] != len(data):
            raise ValueError()
        related = None
        if 'context' in resource:
            context = resource['context']
            if not isinstance(context, dict):
                raise ValueError()
            if 'related' in context:
                references = context['related']
                if not isinstance(references, list) or len(references) != 1:
                    raise ValueError()
                related = _reference(references[0], 'Observation')
        return (data, attachment['contentType'], title, subject, author,
                project_ids[0]['value'], date, related)
    except (ValueError, TypeError, KeyError, OverflowError, binascii.Error):
        raise RuntimeError('Invalid or unsupported project inline DocumentReference.') from None


def _request(method, path, params=None, body=None, headers=None):
    suffix = ' The write may already have succeeded; check before retrying.' if method == 'POST' else ''
    request_headers = {'Accept': 'application/fhir+json'}
    if method == 'POST':
        request_headers.update({'Content-Type': 'application/fhir+json', 'Prefer': 'return=representation'})
    request_headers.update(headers or {})
    try:
        url = f"{FHIR_BASE_URL.rstrip('/')}/{path}"
        kwargs = {'headers': request_headers, 'timeout': 15, 'allow_redirects': False}
        response = requests.post(url, json=body, **kwargs) if method == 'POST' else requests.get(url, params=params, **kwargs)
        response.raise_for_status()
    except requests.exceptions.Timeout:
        raise RuntimeError('DocumentReference request timed out.' + suffix) from None
    except requests.exceptions.ConnectionError:
        raise RuntimeError('DocumentReference connection failed.' + suffix) from None
    except requests.exceptions.HTTPError as error:
        raise RuntimeError(f'DocumentReference request failed with HTTP {error.response.status_code}.' + suffix) from None
    except requests.exceptions.RequestException:
        raise RuntimeError('DocumentReference request failed.' + suffix) from None
    if response.status_code not in ((200, 201) if method == 'POST' else (200,)):
        raise RuntimeError('Unexpected DocumentReference HTTP status; redirects refused.' + suffix)
    try:
        result = response.json()
    except ValueError:
        raise RuntimeError('DocumentReference response contained invalid JSON.' + suffix) from None
    if not isinstance(result, dict):
        raise RuntimeError('DocumentReference response was not an object.' + suffix)
    return result


def get_document_reference(document_id):
    _id(document_id)
    resource = _request('GET', f"DocumentReference/{quote(document_id, safe='')}")
    _validate(resource, document_id)
    return resource


def search_document_references(count=20):
    """Validate one inline-data search page; never follow links or external URLs.

    Full Base64 JSON plus decoded bytes consume memory; count is capped at 20.
    Server total/links are preserved, not a claim of complete pagination.
    """
    if type(count) is not int or not 1 <= count <= 20:
        raise ValueError('DocumentReference page count must be between 1 and 20.')
    bundle = _request('GET', 'DocumentReference', params={'_tag': f'{PROJECT_TAG_SYSTEM}|{PROJECT_TAG_CODE}', '_count': count})
    if bundle.get('resourceType') != 'Bundle' or bundle.get('type') != 'searchset' or not isinstance(bundle.get('entry', []), list):
        raise RuntimeError('Malformed DocumentReference search Bundle.')
    if len(bundle.get('entry', [])) > count:
        raise RuntimeError('DocumentReference search exceeded requested page size.')
    for entry in bundle.get('entry', []):
        if not isinstance(entry, dict):
            raise RuntimeError('Malformed DocumentReference entry.')
        _validate(entry.get('resource'))
    return bundle


def download_document_reference(document_id):
    """GET and validate an inline document; return (bytes, MIME type, filename)."""
    return _validate(get_document_reference(document_id), document_id)[:3]


def create_document_reference(patient_id, practitioner_id, filename, content_type, file_bytes,
                              observation_id=None, document_identifier=None, recorded_datetime=None):
    _id(patient_id)
    _id(practitioner_id)
    if observation_id is not None:
        _id(observation_id)
    title = _filename(filename)
    data = _file(content_type, file_bytes)
    date = _instant(datetime.now(timezone.utc) if recorded_datetime is None else recorded_datetime)
    identifier = str(uuid4()) if document_identifier is None else document_identifier
    if not isinstance(identifier, str) or not re.fullmatch(r'[A-Za-z0-9._-]{1,128}', identifier):
        raise ValueError('Document identifier must be a nonempty synthetic token (maximum 128 characters).')
    for kind, identity, lookup in (('Patient', patient_id, get_patient), ('Practitioner', practitioner_id, get_practitioner)):
        resource = lookup(identity)
        if not isinstance(resource, dict) or resource.get('resourceType') != kind or resource.get('id') != identity or not has_project_tag(resource):
            raise RuntimeError('Document participant identity or project tag could not be verified.')
    related = None
    if observation_id is not None:
        observation = get_observation(observation_id)
        if (not isinstance(observation, dict) or observation.get('resourceType') != 'Observation'
            or observation.get('id') != observation_id or not has_project_tag(observation)
            or not isinstance(observation.get('subject'), dict)
            or observation['subject'].get('reference') != f'Patient/{patient_id}'):
            raise RuntimeError('Observation identity, project tag, or Patient association could not be verified.')
        related = f'Observation/{observation_id}'
    body = {
        'resourceType': 'DocumentReference', 'status': 'current',
        'subject': {'reference': f'Patient/{patient_id}'},
        'author': [{'reference': f'Practitioner/{practitioner_id}'}], 'date': date,
        'identifier': [{'system': IDENTIFIER_SYSTEM, 'value': identifier}],
        'meta': {'tag': [{'system': PROJECT_TAG_SYSTEM, 'code': PROJECT_TAG_CODE}]},
        'content': [{'attachment': {'contentType': content_type, 'title': title,
                    'data': base64.b64encode(data).decode('ascii'), 'size': len(data)}}],
    }
    if related:
        body['context'] = {'related': [{'reference': related}]}
    result = _request('POST', 'DocumentReference', body=body, headers={
        'If-None-Exist': urlencode({'identifier': f'{IDENTIFIER_SYSTEM}|{identifier}'}),
    })
    try:
        if _validate(result) != (data, content_type, title, f'Patient/{patient_id}', f'Practitioner/{practitioner_id}', identifier, date, related):
            raise RuntimeError()
    except RuntimeError:
        raise RuntimeError('Created or existing document failed validation; check before retrying.') from None
    return result
