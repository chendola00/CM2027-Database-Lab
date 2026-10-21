"""Project-scoped R4 bookings. No automatic write retries or overlap prevention.

For safe recovery after ambiguous creation, callers should generate and retain
booking_identifier before calling. The default UUID is generated once per call,
not across separate calls; do not blindly call again without that identifier.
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


BOOKING_IDENTIFIER_SYSTEM = f"urn:kth:cm2027:lab3:booking:{PROJECT_TAG_CODE}"


def _valid_id(value):
    return isinstance(value, str) and re.fullmatch(r"[A-Za-z0-9.-]{1,64}", value) is not None


def _require_id(value):
    if not _valid_id(value):
        raise ValueError("FHIR ID must contain 1–64 letters, digits, hyphens, or periods.")


def _interval(start, end):
    try:
        if any(not isinstance(value, datetime) or value.utcoffset() is None for value in (start, end)):
            raise ValueError()
        first, last = start.astimezone(timezone.utc), end.astimezone(timezone.utc)
        if first >= last:
            raise ValueError()
        return first.isoformat(), last.isoformat()
    except (ValueError, TypeError, OverflowError):
        raise ValueError("Start and end must be timezone-aware datetimes with start before end.") from None


def _resource_times(resource):
    try:
        values = [resource[key] for key in ("start", "end")]
        if any(not isinstance(value, str) or not re.fullmatch(
            r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(?:\.[0-9]+)?(?:Z|[+-][0-9]{2}:[0-9]{2})", value
        ) for value in values):
            raise ValueError()
        return _interval(*(datetime.fromisoformat(value.replace("Z", "+00:00")) for value in values))
    except (KeyError, ValueError, TypeError):
        raise RuntimeError("Appointment has invalid or missing scheduled times.") from None


def _validate_resource(resource, appointment_id=None):
    if (
        not isinstance(resource, dict)
        or resource.get("resourceType") != "Appointment"
        or not _valid_id(resource.get("id"))
        or (appointment_id is not None and resource["id"] != appointment_id)
        or not has_project_tag(resource)
    ):
        raise RuntimeError("Invalid Appointment identity or project tag.")
    if not isinstance(resource.get("status"), str) or resource["status"] not in {
        "proposed", "pending", "booked", "arrived", "fulfilled", "cancelled",
        "noshow", "entered-in-error", "checked-in", "waitlist",
    }:
        raise RuntimeError("Invalid Appointment status.")
    _resource_times(resource)
    participants = resource.get("participant")
    if not isinstance(participants, list) or not participants:
        raise RuntimeError("Appointment participants are missing or malformed.")
    for participant in participants:
        if (
            not isinstance(participant, dict)
            or not isinstance(participant.get("status"), str)
            or participant.get("status") not in {"accepted", "declined", "tentative", "needs-action"}
            or not isinstance(participant.get("actor"), dict)
            or not isinstance(participant["actor"].get("reference"), str)
            or not re.fullmatch(r"(?:Patient|Practitioner)/[A-Za-z0-9.-]{1,64}", participant["actor"]["reference"])
        ):
            raise RuntimeError("Appointment contains unsupported or malformed participants.")
    return resource


def _participant_signatures(participants):
    """Compare identity/status multiplicities, ignoring harmless server metadata.

    Call only after structural validation. A list rather than a set preserves
    duplicate identities so extra participants cannot disappear in comparison.
    """
    return sorted((item["actor"]["reference"], item["status"]) for item in participants)


def _request(method, path, params=None, body=None, extra_headers=None):
    writing = method != "GET"
    suffix = " The write may already have succeeded; check before retrying." if writing else ""
    headers = {"Accept": "application/fhir+json"}
    if writing:
        headers.update({"Content-Type": "application/fhir+json", "Prefer": "return=representation"})
    headers.update(extra_headers or {})
    try:
        url = f"{FHIR_BASE_URL.rstrip('/')}/{path}"
        kwargs = {"headers": headers, "timeout": 15, "allow_redirects": False}
        if method == "GET":
            response = requests.get(url, params=params, **kwargs)
        elif method == "POST":
            response = requests.post(url, json=body, **kwargs)
        else:
            response = requests.put(url, json=body, **kwargs)
        response.raise_for_status()
    except requests.exceptions.Timeout:
        raise RuntimeError("FHIR Appointment request timed out." + suffix) from None
    except requests.exceptions.ConnectionError:
        raise RuntimeError("FHIR Appointment connection failed." + suffix) from None
    except requests.exceptions.HTTPError as error:
        status = error.response.status_code
        if status in (409, 412):
            raise RuntimeError(
                f"FHIR Appointment conflict (HTTP {status}); reload and review before retrying."
            ) from None
        raise RuntimeError(f"FHIR Appointment request failed with HTTP {status}." + suffix) from None
    except requests.exceptions.RequestException:
        raise RuntimeError("FHIR Appointment request failed." + suffix) from None
    allowed = (200, 201) if method == "POST" else (200,)
    if response.status_code not in allowed:
        raise RuntimeError("Unexpected FHIR Appointment response status; redirects are refused." + suffix)
    try:
        resource = response.json()
    except ValueError:
        raise RuntimeError("FHIR Appointment response contained invalid JSON." + suffix) from None
    if not isinstance(resource, dict):
        raise RuntimeError("FHIR Appointment response was not a resource object." + suffix)
    return resource


def get_appointment(appointment_id):
    """Read a project Appointment in this backend's scheduled participant subset."""
    _require_id(appointment_id)
    return _validate_resource(_request("GET", f"Appointment/{quote(appointment_id, safe='')}"), appointment_id)


def search_appointments(count=20):
    """Read one search page only; preserve server total/links without claiming completeness.

    Invalid, foreign-tagged, or unsupported entries fail the page closed.
    Referenced participants are not fetched by read/search.
    """
    if type(count) is not int or count < 1:
        raise ValueError("Appointment search count must be a positive integer.")
    bundle = _request("GET", "Appointment", params={
        "_tag": f"{PROJECT_TAG_SYSTEM}|{PROJECT_TAG_CODE}", "_count": count,
    })
    if bundle.get("resourceType") != "Bundle" or bundle.get("type") != "searchset":
        raise RuntimeError("FHIR server did not return an Appointment search Bundle.")
    entries = bundle.get("entry", [])
    if not isinstance(entries, list):
        raise RuntimeError("Malformed Appointment search entries.")
    for entry in entries:
        if not isinstance(entry, dict):
            raise RuntimeError("Malformed Appointment search entry.")
        _validate_resource(entry.get("resource"))
    return bundle


def create_appointment(patient_id, practitioner_id, start, end, booking_identifier=None):
    """Return a new (201) or matching existing (200) conditional booking.

    Both outcomes return the unchanged resource dictionary. An existing booking
    must match the requested content; identifier reuse with other content fails.
    Keep a caller-supplied identifier for manual recovery from ambiguous writes.
    """
    _require_id(patient_id)
    _require_id(practitioner_id)
    start_text, end_text = _interval(start, end)
    identifier = str(uuid4()) if booking_identifier is None else booking_identifier
    if not isinstance(identifier, str) or not re.fullmatch(r"[A-Za-z0-9._-]{1,128}", identifier):
        raise ValueError("Booking identifier must be a nonempty synthetic token (maximum 128 characters).")
    for resource, kind, resource_id in (
        (get_patient(patient_id), "Patient", patient_id),
        (get_practitioner(practitioner_id), "Practitioner", practitioner_id),
    ):
        if not isinstance(resource, dict) or resource.get("resourceType") != kind or resource.get("id") != resource_id or not has_project_tag(resource):
            raise RuntimeError("Appointment participant identity or project tag could not be verified.")
    participants = [
        {"actor": {"reference": f"Patient/{patient_id}"}, "status": "accepted"},
        {"actor": {"reference": f"Practitioner/{practitioner_id}"}, "status": "accepted"},
    ]
    body = {
        "resourceType": "Appointment", "status": "booked", "start": start_text, "end": end_text,
        "participant": participants,
        "meta": {"tag": [{"system": PROJECT_TAG_SYSTEM, "code": PROJECT_TAG_CODE}]},
        "identifier": [{"system": BOOKING_IDENTIFIER_SYSTEM, "value": identifier}],
    }
    result = _request("POST", "Appointment", body=body, extra_headers={
        "If-None-Exist": urlencode({"identifier": f"{BOOKING_IDENTIFIER_SYSTEM}|{identifier}"}),
    })
    try:
        _validate_resource(result)
        identifiers = result.get("identifier", [])
        if (
            result.get("status") != "booked"
            or _resource_times(result) != (start_text, end_text)
            or _participant_signatures(result["participant"]) != _participant_signatures(participants)
            or not isinstance(identifiers, list)
            or not any(isinstance(item, dict) and item.get("system") == BOOKING_IDENTIFIER_SYSTEM and item.get("value") == identifier for item in identifiers)
        ):
            raise RuntimeError("Conditional booking does not match the requested booking.")
    except RuntimeError:
        raise RuntimeError("Created or pre-existing Appointment failed booking validation; check before retrying.") from None
    return result


def update_appointment(appointment_id, start, end, expected_version_id):
    """Reschedule only, protecting both preview freshness and the PUT version."""
    _require_id(appointment_id)
    _require_id(expected_version_id)
    times = _interval(start, end)
    current = get_appointment(appointment_id)
    if current["status"] != "booked":
        raise RuntimeError("Only booked Appointments can be rescheduled.")
    version = current["meta"].get("versionId")
    if not _valid_id(version) or version != expected_version_id:
        raise RuntimeError("Appointment preview is stale or version unavailable; reload before updating.")
    # Verify existing participant targets before permitting a write.
    for participant in current["participant"]:
        kind, resource_id = participant["actor"]["reference"].split('/')
        resource = get_patient(resource_id) if kind == "Patient" else get_practitioner(resource_id)
        if not isinstance(resource, dict) or resource.get("resourceType") != kind or resource.get("id") != resource_id or not has_project_tag(resource):
            raise RuntimeError("Appointment participant identity or project tag could not be verified.")
    body = deepcopy(current)
    body["start"], body["end"] = times
    result = _request("PUT", f"Appointment/{quote(appointment_id, safe='')}", body=body,
                      extra_headers={"If-Match": f'W/"{version}"'})
    try:
        _validate_resource(result, appointment_id)
        if result["participant"] != current["participant"] or _resource_times(result) != times or result["status"] != current["status"]:
            raise RuntimeError("Updated Appointment differs from requested reschedule.")
    except RuntimeError:
        raise RuntimeError("Updated Appointment failed validation; the update may have succeeded, check before retrying.") from None
    return result
