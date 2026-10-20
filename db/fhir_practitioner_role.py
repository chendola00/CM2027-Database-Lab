import re
from urllib.parse import quote

import requests

from db.fhir_connection import FHIR_BASE_URL
from db.fhir_organization import get_project_organization
from db.fhir_practitioner import get_practitioner
from db.fhir_project import PROJECT_TAG_SYSTEM, PROJECT_TAG_CODE, has_project_tag


def _validate_id(resource_id):
    if (
        not isinstance(resource_id, str)
        or not re.fullmatch(r"[A-Za-z0-9.-]{1,64}", resource_id)
    ):
        raise ValueError("FHIR ID must contain 1–64 letters, digits, hyphens, or periods.")


def _valid_reference(resource, field, resource_type):
    reference = resource.get(field)
    if not isinstance(reference, dict):
        return False
    value = reference.get("reference")
    return isinstance(value, str) and re.fullmatch(
        rf"{resource_type}/[A-Za-z0-9.-]{{1,64}}", value
    ) is not None


def _valid_role(resource):
    """Require this project's role and local, unversioned endpoint references."""
    return (
        isinstance(resource, dict)
        and resource.get("resourceType") == "PractitionerRole"
        and isinstance(resource.get("id"), str)
        and re.fullmatch(r"[A-Za-z0-9.-]{1,64}", resource["id"]) is not None
        and has_project_tag(resource)
        and _valid_reference(resource, "practitioner", "Practitioner")
        and _valid_reference(resource, "organization", "Organization")
    )


def _request_role_json(path, params=None, resource=None):
    creating = resource is not None
    uncertain = (
        " The role may already have been created; check before retrying."
        if creating else ""
    )
    headers = {"Accept": "application/fhir+json"}
    try:
        url = f"{FHIR_BASE_URL.rstrip('/')}/{path}"
        if creating:
            headers["Content-Type"] = "application/fhir+json"
            headers["Prefer"] = "return=representation"
            response = requests.post(url, json=resource, headers=headers, timeout=15)
        else:
            response = requests.get(url, params=params, headers=headers, timeout=15)
        response.raise_for_status()
    except requests.exceptions.Timeout:
        raise RuntimeError("FHIR PractitionerRole request timed out." + uncertain) from None
    except requests.exceptions.ConnectionError:
        raise RuntimeError("Could not connect to the FHIR server." + uncertain) from None
    except requests.exceptions.HTTPError as error:
        raise RuntimeError(
            "FHIR PractitionerRole request failed with HTTP status "
            f"{error.response.status_code}." + uncertain
        ) from None
    except requests.exceptions.RequestException:
        raise RuntimeError("FHIR PractitionerRole request failed." + uncertain) from None

    try:
        result = response.json()
    except ValueError:
        raise RuntimeError(
            "FHIR server returned invalid JSON for PractitionerRole request." + uncertain
        ) from None
    if not isinstance(result, dict):
        raise RuntimeError("FHIR server did not return a JSON resource object." + uncertain)
    return result


def get_practitioner_role(role_id):
    """Return a project role with matching ID and valid relative references."""
    _validate_id(role_id)
    resource = _request_role_json(f"PractitionerRole/{quote(role_id, safe='')}")
    if not _valid_role(resource) or resource["id"] != role_id:
        raise RuntimeError(
            "FHIR server did not return the requested project PractitionerRole "
            "with valid Practitioner and Organization references."
        )
    return resource


def search_practitioner_roles(practitioner_id=None, organization_id=None, count=20):
    """Return one filtered search Bundle page; no referenced resources are fetched.

    Only project roles with valid relative references and matching optional
    filters are retained. Server total/links are preserved, not locally verified.
    Each subsequent page requires the same local verification.
    """
    if isinstance(count, bool) or not isinstance(count, int) or count < 1:
        raise ValueError("PractitionerRole search count must be a positive integer.")
    params = {"_tag": f"{PROJECT_TAG_SYSTEM}|{PROJECT_TAG_CODE}", "_count": count}
    if practitioner_id is not None:
        _validate_id(practitioner_id)
        params["practitioner"] = f"Practitioner/{practitioner_id}"
    if organization_id is not None:
        _validate_id(organization_id)
        params["organization"] = f"Organization/{organization_id}"

    bundle = _request_role_json("PractitionerRole", params=params)
    if bundle.get("resourceType") != "Bundle" or bundle.get("type") != "searchset":
        raise RuntimeError("FHIR server did not return a PractitionerRole search Bundle.")
    entries = bundle.get("entry", [])
    if not isinstance(entries, list):
        raise RuntimeError("FHIR server returned invalid search Bundle entries.")
    filtered_entries = []
    for entry in entries:
        if not isinstance(entry, dict):
            raise RuntimeError("FHIR server returned an invalid search Bundle entry.")
        resource = entry.get("resource")
        if not _valid_role(resource):
            continue
        if practitioner_id is not None and resource["practitioner"]["reference"] != params["practitioner"]:
            continue
        if organization_id is not None and resource["organization"]["reference"] != params["organization"]:
            continue
        filtered_entries.append(entry)
    filtered_bundle = bundle.copy()
    filtered_bundle["entry"] = filtered_entries
    return filtered_bundle


def create_practitioner_role(practitioner_id, organization_id):
    """Link a verified project Practitioner and Organization; never retry POST."""
    _validate_id(practitioner_id)
    _validate_id(organization_id)
    practitioner = get_practitioner(practitioner_id)
    organization = get_project_organization(organization_id)
    for resource, resource_type, resource_id in (
        (practitioner, "Practitioner", practitioner_id),
        (organization, "Organization", organization_id),
    ):
        if (
            not isinstance(resource, dict)
            or resource.get("resourceType") != resource_type
            or resource.get("id") != resource_id
            or not has_project_tag(resource)
        ):
            raise RuntimeError(f"Could not verify the project {resource_type}; creation refused.")

    role = {
        "resourceType": "PractitionerRole",
        "active": True,
        "practitioner": {"reference": f"Practitioner/{practitioner_id}"},
        "organization": {"reference": f"Organization/{organization_id}"},
        "meta": {"tag": [{"system": PROJECT_TAG_SYSTEM, "code": PROJECT_TAG_CODE}]},
    }
    result = _request_role_json("PractitionerRole", resource=role)
    if (
        not _valid_role(result)
        or result["practitioner"]["reference"] != role["practitioner"]["reference"]
        or result["organization"]["reference"] != role["organization"]["reference"]
    ):
        raise RuntimeError(
            "FHIR server did not return a valid project PractitionerRole with "
            "the requested references. The role may already have been created; "
            "check before retrying."
        )
    return result
