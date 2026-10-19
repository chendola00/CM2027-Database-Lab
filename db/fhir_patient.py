import re
from copy import deepcopy
from datetime import date
from urllib.parse import quote

import requests

from db.fhir_connection import FHIR_BASE_URL
from db.fhir_organization import get_organization
from db.fhir_project import PROJECT_TAG_SYSTEM, PROJECT_TAG_CODE, has_project_tag


def _get_patient_json(path, params=None):
    try:
        response = requests.get(
            f"{FHIR_BASE_URL.rstrip('/')}/{path}",
            params=params,
            headers={"Accept": "application/fhir+json"},
            timeout=15,
        )
        response.raise_for_status()
    except requests.exceptions.Timeout:
        raise RuntimeError("FHIR Patient request timed out.") from None
    except requests.exceptions.ConnectionError:
        raise RuntimeError("Could not connect to the FHIR server.") from None
    except requests.exceptions.HTTPError as error:
        raise RuntimeError(
            "FHIR Patient request failed with HTTP status "
            f"{error.response.status_code}."
        ) from None
    except requests.exceptions.RequestException:
        raise RuntimeError(
            "FHIR Patient request failed. Check the server configuration."
        ) from None

    try:
        resource = response.json()
    except ValueError:
        raise RuntimeError(
            "FHIR server returned invalid JSON for Patient request."
        ) from None

    if not isinstance(resource, dict):
        raise RuntimeError("FHIR server did not return a JSON resource object.")

    return resource


def get_patient(patient_id):
    """Return a Patient only if its ID and project tag match."""
    if (
        not isinstance(patient_id, str)
        or not re.fullmatch(r"[A-Za-z0-9.-]{1,64}", patient_id)
    ):
        raise ValueError(
            "Patient ID must contain 1–64 letters, digits, hyphens, or periods."
        )

    resource = _get_patient_json(f"Patient/{quote(patient_id, safe='')}")
    if resource.get("resourceType") != "Patient" or resource.get("id") != patient_id:
        raise RuntimeError("FHIR server did not return the requested Patient.")
    if not has_project_tag(resource):
        raise RuntimeError("Patient does not have the configured project tag.")

    return resource


def search_patients(count=20):
    """Return one search Bundle page, retaining only project-tagged Patients.

    Links and total are preserved as server metadata: total is not a locally
    verified count, and next-page resources must be checked separately.
    Non-Patient and untagged entries are omitted; retained entries are unchanged.
    """
    if isinstance(count, bool) or not isinstance(count, int) or count < 1:
        raise ValueError("Patient search count must be a positive integer.")

    bundle = _get_patient_json(
        "Patient",
        params={
            "_tag": f"{PROJECT_TAG_SYSTEM}|{PROJECT_TAG_CODE}",
            "_count": count,
        },
    )
    if bundle.get("resourceType") != "Bundle" or bundle.get("type") != "searchset":
        raise RuntimeError("FHIR server did not return a Patient search Bundle.")

    entries = bundle.get("entry", [])
    if not isinstance(entries, list):
        raise RuntimeError("FHIR server returned invalid search Bundle entries.")

    filtered_entries = []
    for entry in entries:
        if not isinstance(entry, dict):
            raise RuntimeError("FHIR server returned an invalid search Bundle entry.")
        resource = entry.get("resource")
        if (
            isinstance(resource, dict)
            and resource.get("resourceType") == "Patient"
            and has_project_tag(resource)
        ):
            filtered_entries.append(entry)

    filtered_bundle = bundle.copy()
    filtered_bundle["entry"] = filtered_entries
    return filtered_bundle


def update_patient(patient_id, name, birth_date):
    """Update a project Patient's first name text and birth date only."""
    cleaned_name, birth_date = _validate_patient_details(name, birth_date)
    patient = deepcopy(get_patient(patient_id))

    names = patient.get("name", [])
    if not isinstance(names, list) or (names and not isinstance(names[0], dict)):
        raise RuntimeError("Patient has an invalid name structure; update refused.")
    if not names:
        names = [{}]
        patient["name"] = names
    names[0]["text"] = cleaned_name
    patient["birthDate"] = birth_date.isoformat()

    headers = {
        "Content-Type": "application/fhir+json",
        "Accept": "application/fhir+json",
        "Prefer": "return=representation",
    }
    version_id = patient.get("meta", {}).get("versionId")
    if version_id is not None:
        if (
            not isinstance(version_id, str)
            or not re.fullmatch(r"[A-Za-z0-9.-]{1,64}", version_id)
        ):
            raise RuntimeError("Patient has an invalid version ID; update refused.")
        headers["If-Match"] = f'W/"{version_id}"'

    try:
        response = requests.put(
            f"{FHIR_BASE_URL.rstrip('/')}/Patient/{quote(patient_id, safe='')}",
            json=patient,
            headers=headers,
            timeout=15,
        )
        response.raise_for_status()
    except requests.exceptions.Timeout:
        raise RuntimeError(
            "FHIR Patient update request timed out. "
            "The update may already have succeeded; check before retrying."
        ) from None
    except requests.exceptions.ConnectionError:
        raise RuntimeError(
            "FHIR Patient update request had a connection failure. "
            "The update may already have succeeded; check before retrying."
        ) from None
    except requests.exceptions.HTTPError as error:
        status = error.response.status_code
        if status in (409, 412):
            raise RuntimeError(
                f"FHIR Patient update conflict (HTTP {status}). "
                "Fetch and review the latest Patient before retrying."
            ) from None
        raise RuntimeError(
            f"FHIR Patient update request failed with HTTP status {status}. "
            "If the outcome is uncertain, check before retrying."
        ) from None
    except requests.exceptions.RequestException:
        raise RuntimeError(
            "FHIR Patient update request failed. "
            "The update may already have succeeded; check before retrying."
        ) from None

    try:
        resource = response.json()
    except ValueError:
        raise RuntimeError(
            "FHIR server returned invalid JSON after Patient update. "
            "The update may already have succeeded; check before retrying."
        ) from None

    if (
        not isinstance(resource, dict)
        or resource.get("resourceType") != "Patient"
        or resource.get("id") != patient_id
        or not has_project_tag(resource)
    ):
        raise RuntimeError(
            "FHIR server did not return the updated Patient with the requested "
            "ID and configured project tag. "
            "The update may already have succeeded; check before retrying."
        )

    return resource


def delete_patient(patient_id):
    """Delete a verified project Patient, using its version when available."""
    if (
        not isinstance(patient_id, str)
        or not re.fullmatch(r"[A-Za-z0-9.-]{1,64}", patient_id)
    ):
        raise ValueError(
            "Patient ID must contain 1–64 letters, digits, hyphens, or periods."
        )

    patient = get_patient(patient_id)
    headers = {"Accept": "application/fhir+json"}
    version_id = patient.get("meta", {}).get("versionId")
    if version_id is not None:
        if (
            not isinstance(version_id, str)
            or not re.fullmatch(r"[A-Za-z0-9.-]{1,64}", version_id)
        ):
            raise RuntimeError("Patient has an invalid version ID; deletion refused.")
        headers["If-Match"] = f'W/"{version_id}"'

    try:
        response = requests.delete(
            f"{FHIR_BASE_URL.rstrip('/')}/Patient/{quote(patient_id, safe='')}",
            headers=headers,
            timeout=15,
        )
        response.raise_for_status()
    except requests.exceptions.Timeout:
        raise RuntimeError(
            "FHIR Patient delete request timed out. "
            "Deletion may already have succeeded; check before retrying."
        ) from None
    except requests.exceptions.ConnectionError:
        raise RuntimeError(
            "FHIR Patient delete request had a connection failure. "
            "Deletion may already have succeeded; check before retrying."
        ) from None
    except requests.exceptions.HTTPError as error:
        status = error.response.status_code
        if status in (409, 412):
            raise RuntimeError(
                f"FHIR Patient deletion conflict (HTTP {status}). "
                "Fetch and review the latest Patient and any dependencies "
                "before retrying."
            ) from None
        raise RuntimeError(
            f"FHIR Patient delete request failed with HTTP status {status}. "
            "If the outcome is uncertain, check before retrying."
        ) from None
    except requests.exceptions.RequestException:
        raise RuntimeError(
            "FHIR Patient delete request failed. "
            "Deletion may already have succeeded; check before retrying."
        ) from None

    if response.status_code not in (200, 202, 204):
        raise RuntimeError(
            "FHIR Patient delete request returned unexpected HTTP status "
            f"{response.status_code}. Check the outcome before retrying."
        )

    return True


def _validate_patient_details(name, birth_date):
    """Return a cleaned name and validated birth date."""
    if not isinstance(name, str) or not name.strip():
        raise ValueError("Patient name must be a non-empty string.")
    cleaned_name = name.strip()

    if isinstance(birth_date, str):
        if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", birth_date):
            raise ValueError("Birth date must use ISO YYYY-MM-DD format.")
        try:
            birth_date = date.fromisoformat(birth_date)
        except ValueError:
            raise ValueError("Birth date must be a real calendar date.") from None
    elif type(birth_date) is not date:
        raise ValueError("Birth date must be a date or ISO YYYY-MM-DD string.")

    if not date(1900, 1, 1) <= birth_date <= date.today():
        raise ValueError("Birth date must be between 1900-01-01 and today.")

    return cleaned_name, birth_date


def create_patient(name, birth_date, organization_id=None):
    """Create a synthetic project Patient with an optional verified Organization."""
    cleaned_name, birth_date = _validate_patient_details(name, birth_date)

    patient = {
        "resourceType": "Patient",
        "active": True,
        "name": [{"text": cleaned_name}],
        "birthDate": birth_date.isoformat(),
        "meta": {
            "tag": [{"system": PROJECT_TAG_SYSTEM, "code": PROJECT_TAG_CODE}]
        },
    }

    if organization_id is not None:
        if (
            not isinstance(organization_id, str)
            or not re.fullmatch(r"[A-Za-z0-9.-]{1,64}", organization_id)
        ):
            raise ValueError(
                "Organization ID must contain 1–64 letters, digits, hyphens, or periods."
            )
        organization = get_organization(organization_id)
        if (
            organization.get("resourceType") != "Organization"
            or organization.get("id") != organization_id
        ):
            raise RuntimeError("FHIR server did not return the requested Organization.")
        if not has_project_tag(organization):
            raise ValueError(
                "Organization must already have the configured project tag. "
                "Untagged or other-project Organizations cannot be referenced."
            )
        patient["managingOrganization"] = {
            "reference": f"Organization/{organization_id}"
        }

    try:
        response = requests.post(
            f"{FHIR_BASE_URL.rstrip('/')}/Patient",
            json=patient,
            headers={
                "Content-Type": "application/fhir+json",
                "Accept": "application/fhir+json",
                "Prefer": "return=representation",
            },
            timeout=15,
        )
        response.raise_for_status()
    except requests.exceptions.Timeout:
        raise RuntimeError(
            "FHIR Patient create request timed out. "
            "The Patient may already have been created; check before retrying."
        ) from None
    except requests.exceptions.ConnectionError:
        raise RuntimeError(
            "FHIR Patient create request had a connection failure. "
            "The Patient may already have been created; check before retrying."
        ) from None
    except requests.exceptions.HTTPError as error:
        raise RuntimeError(
            "FHIR Patient create request failed with HTTP status "
            f"{error.response.status_code}. "
            "If the outcome is uncertain, check before retrying."
        ) from None
    except requests.exceptions.RequestException:
        raise RuntimeError(
            "FHIR Patient create request failed. "
            "The Patient may already have been created; check before retrying."
        ) from None

    try:
        resource = response.json()
    except ValueError:
        raise RuntimeError(
            "FHIR server returned invalid JSON after Patient creation. "
            "The Patient may already have been created; check before retrying."
        ) from None

    if (
        not isinstance(resource, dict)
        or resource.get("resourceType") != "Patient"
        or not isinstance(resource.get("id"), str)
        or not re.fullmatch(r"[A-Za-z0-9.-]{1,64}", resource["id"])
        or not has_project_tag(resource)
    ):
        raise RuntimeError(
            "FHIR server did not return a Patient with a valid assigned ID "
            "and the configured project tag. "
            "The Patient may already have been created; check before retrying."
        )

    return resource
