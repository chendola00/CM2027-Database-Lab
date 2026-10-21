"""Synthetic project heart-rate observations; no automatic write retries.

Retain a caller-generated measurement identifier for recovery. The optional
default UUID is generated once per call, not across separate attempts.
"""

import math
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


IDENTIFIER_SYSTEM = f"urn:kth:cm2027:lab3:heart-rate:{PROJECT_TAG_CODE}"
CATEGORY_SYSTEM = "http://terminology.hl7.org/CodeSystem/observation-category"
LOINC = "http://loinc.org"
UCUM = "http://unitsofmeasure.org"


def _id(value):
    if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9.-]{1,64}", value):
        raise ValueError("FHIR ID must contain 1–64 letters, digits, hyphens, or periods.")
    return value


def _measurement(moment, value):
    try:
        if not isinstance(moment, datetime) or moment.utcoffset() is None:
            raise ValueError()
        timestamp = moment.astimezone(timezone.utc).isoformat()
    except (ValueError, TypeError, OverflowError):
        raise ValueError("Measurement time must be a timezone-aware datetime.") from None
    try:
        valid = type(value) in (int, float) and math.isfinite(value) and value > 0
    except OverflowError:
        valid = False
    if not valid:
        raise ValueError("Heart rate must be a finite positive number, not a boolean.")
    return timestamp, value


def _has_code(concept, system, code):
    if not isinstance(concept, dict) or not isinstance(concept.get("coding"), list):
        return False
    return any(isinstance(item, dict) and item.get("system") == system and item.get("code") == code
               for item in concept["coding"])


def _reference(value, kind):
    return (isinstance(value, dict) and isinstance(value.get("reference"), str)
            and re.fullmatch(rf"{kind}/[A-Za-z0-9.-]{{1,64}}", value["reference"]) is not None)


def _validate(resource, observation_id=None):
    """Validate only the supported final/amended scalar heart-rate subset."""
    try:
        if not isinstance(resource, dict) or resource.get("resourceType") != "Observation":
            raise ValueError()
        _id(resource.get("id"))
        if observation_id is not None and resource["id"] != observation_id:
            raise ValueError()
        if not has_project_tag(resource) or resource.get("status") not in ("final", "amended"):
            raise ValueError()
        categories = resource.get("category")
        if not isinstance(categories, list) or not any(_has_code(c, CATEGORY_SYSTEM, "vital-signs") for c in categories):
            raise ValueError()
        if not _has_code(resource.get("code"), LOINC, "8867-4") or not _reference(resource.get("subject"), "Patient"):
            raise ValueError()
        performers = resource.get("performer")
        if not isinstance(performers, list) or len(performers) != 1 or not _reference(performers[0], "Practitioner"):
            raise ValueError()
        moment = resource.get("effectiveDateTime")
        if not isinstance(moment, str) or not re.fullmatch(
            r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(?:\.[0-9]+)?(?:Z|[+-][0-9]{2}:[0-9]{2})", moment
        ):
            raise ValueError()
        quantity = resource.get("valueQuantity")
        if not isinstance(quantity, dict) or quantity.get("system") != UCUM or quantity.get("code") != "/min" or "comparator" in quantity:
            raise ValueError()
        measurement = _measurement(datetime.fromisoformat(moment.replace("Z", "+00:00")), quantity.get("value"))
        if any(key.startswith("value") and key != "valueQuantity" for key in resource) or any(
            key.startswith("effective") and key != "effectiveDateTime" for key in resource
        ) or "dataAbsentReason" in resource or "component" in resource:
            raise ValueError()
        identifiers = resource.get("identifier")
        if not isinstance(identifiers, list) or any(not isinstance(item, dict) for item in identifiers):
            raise ValueError()
        project_ids = [item for item in identifiers if item.get("system") == IDENTIFIER_SYSTEM]
        if len(project_ids) != 1 or not isinstance(project_ids[0].get("value"), str) or not re.fullmatch(r"[A-Za-z0-9._-]{1,128}", project_ids[0]["value"]):
            raise ValueError()
        return measurement, project_ids[0]["value"]
    except (ValueError, TypeError, KeyError, OverflowError):
        raise RuntimeError("Invalid or unsupported project heart-rate Observation.") from None


def _verify_participants(patient_id, practitioner_id):
    for kind, resource_id, lookup in (("Patient", patient_id, get_patient), ("Practitioner", practitioner_id, get_practitioner)):
        _id(resource_id)
        resource = lookup(resource_id)
        if not isinstance(resource, dict) or resource.get("resourceType") != kind or resource.get("id") != resource_id or not has_project_tag(resource):
            raise RuntimeError("Measurement participant identity or project tag could not be verified.")


def _request(method, path, params=None, body=None, headers=None):
    writing = method != "GET"
    suffix = " The write may already have succeeded; check before retrying." if writing else ""
    request_headers = {"Accept": "application/fhir+json"}
    if writing:
        request_headers.update({"Content-Type": "application/fhir+json", "Prefer": "return=representation"})
    request_headers.update(headers or {})
    try:
        url = f"{FHIR_BASE_URL.rstrip('/')}/{path}"
        kwargs = {"headers": request_headers, "timeout": 15, "allow_redirects": False}
        if method == "GET":
            response = requests.get(url, params=params, **kwargs)
        elif method == "POST":
            response = requests.post(url, json=body, **kwargs)
        else:
            response = requests.put(url, json=body, **kwargs)
        response.raise_for_status()
    except requests.exceptions.Timeout:
        raise RuntimeError("FHIR Observation request timed out." + suffix) from None
    except requests.exceptions.ConnectionError:
        raise RuntimeError("FHIR Observation connection failed." + suffix) from None
    except requests.exceptions.HTTPError as error:
        status = error.response.status_code
        if status in (409, 412):
            raise RuntimeError(f"FHIR Observation conflict (HTTP {status}); reload and review before retrying.") from None
        raise RuntimeError(f"FHIR Observation request failed with HTTP {status}." + suffix) from None
    except requests.exceptions.RequestException:
        raise RuntimeError("FHIR Observation request failed." + suffix) from None
    if response.status_code not in ((200, 201) if method == "POST" else (200,)):
        raise RuntimeError("Unexpected FHIR Observation response status; redirects are refused." + suffix)
    try:
        resource = response.json()
    except ValueError:
        raise RuntimeError("FHIR Observation response contained invalid JSON." + suffix) from None
    if not isinstance(resource, dict):
        raise RuntimeError("FHIR Observation response was not an object." + suffix)
    return resource


def get_observation(observation_id):
    _id(observation_id)
    resource = _request("GET", f"Observation/{quote(observation_id, safe='')}")
    _validate(resource, observation_id)
    return resource


def search_observations(count=20):
    """Return one project search page only; unsupported/foreign entries fail closed.

    Server totals and next links are preserved, not a claim of full collection.
    """
    if type(count) is not int or count < 1:
        raise ValueError("Observation search count must be a positive integer.")
    bundle = _request("GET", "Observation", params={"_tag": f"{PROJECT_TAG_SYSTEM}|{PROJECT_TAG_CODE}", "_count": count})
    if bundle.get("resourceType") != "Bundle" or bundle.get("type") != "searchset" or not isinstance(bundle.get("entry", []), list):
        raise RuntimeError("Malformed Observation search Bundle.")
    for entry in bundle.get("entry", []):
        if not isinstance(entry, dict):
            raise RuntimeError("Malformed Observation search entry.")
        _validate(entry.get("resource"))
    return bundle


def create_heart_rate_observation(patient_id, practitioner_id, effective_datetime, heart_rate, measurement_identifier=None):
    _id(patient_id)
    _id(practitioner_id)
    moment, value = _measurement(effective_datetime, heart_rate)
    identifier = str(uuid4()) if measurement_identifier is None else measurement_identifier
    if not isinstance(identifier, str) or not re.fullmatch(r"[A-Za-z0-9._-]{1,128}", identifier):
        raise ValueError("Measurement identifier must be a nonempty synthetic token (maximum 128 characters).")
    _verify_participants(patient_id, practitioner_id)
    body = {
        "resourceType": "Observation", "status": "final",
        "category": [{"coding": [{"system": CATEGORY_SYSTEM, "code": "vital-signs"}]}],
        "code": {"coding": [{"system": LOINC, "code": "8867-4", "display": "Heart rate"}]},
        "subject": {"reference": f"Patient/{patient_id}"},
        "performer": [{"reference": f"Practitioner/{practitioner_id}"}],
        "effectiveDateTime": moment,
        "valueQuantity": {"value": value, "unit": "beats/minute", "system": UCUM, "code": "/min"},
        "meta": {"tag": [{"system": PROJECT_TAG_SYSTEM, "code": PROJECT_TAG_CODE}]},
        "identifier": [{"system": IDENTIFIER_SYSTEM, "value": identifier}],
    }
    result = _request("POST", "Observation", body=body, headers={
        "If-None-Exist": urlencode({"identifier": f"{IDENTIFIER_SYSTEM}|{identifier}"}),
    })
    try:
        actual, actual_id = _validate(result)
        if (actual != (moment, value) or actual_id != identifier or result["status"] != "final"
            or result["subject"]["reference"] != body["subject"]["reference"]
            or result["performer"][0]["reference"] != body["performer"][0]["reference"]):
            raise RuntimeError()
    except RuntimeError:
        raise RuntimeError("Created or existing Observation failed measurement validation; check before retrying.") from None
    return result


def update_heart_rate_observation(observation_id, effective_datetime, heart_rate, expected_version_id):
    _id(observation_id)
    _id(expected_version_id)
    moment, value = _measurement(effective_datetime, heart_rate)
    current = get_observation(observation_id)
    version = current["meta"].get("versionId")
    if not isinstance(version, str) or version != expected_version_id:
        raise RuntimeError("Observation preview is stale or version unavailable; reload before correcting.")
    _id(version)
    _verify_participants(current["subject"]["reference"].split('/')[1], current["performer"][0]["reference"].split('/')[1])
    body = deepcopy(current)
    body["status"], body["effectiveDateTime"] = "amended", moment
    body["valueQuantity"]["value"] = value
    result = _request("PUT", f"Observation/{quote(observation_id, safe='')}", body=body,
                      headers={"If-Match": f'W/"{version}"'})
    try:
        actual, _ = _validate(result, observation_id)
        if (actual != (moment, value) or result["status"] != "amended"
            or any(result[field] != current[field] for field in ("subject", "performer", "identifier"))):
            raise RuntimeError()
    except RuntimeError:
        raise RuntimeError("Corrected Observation failed validation; the write may have succeeded, check before retrying.") from None
    return result
