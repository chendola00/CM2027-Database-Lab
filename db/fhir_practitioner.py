import re
from copy import deepcopy
from urllib.parse import quote

import requests

from db.fhir_connection import FHIR_BASE_URL
from db.fhir_project import PROJECT_TAG_SYSTEM, PROJECT_TAG_CODE, has_project_tag


def _request_practitioner_json(method, path, params=None, resource=None):
    headers = {"Accept": "application/fhir+json"}
    creating = method == "POST"
    uncertain = (
        " The Practitioner may already have been created; check before retrying."
        if creating else ""
    )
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
        raise RuntimeError(
            "FHIR Practitioner request timed out." + uncertain
        ) from None
    except requests.exceptions.ConnectionError:
        raise RuntimeError(
            "Could not connect to the FHIR server." + uncertain
        ) from None
    except requests.exceptions.HTTPError as error:
        raise RuntimeError(
            "FHIR Practitioner request failed with HTTP status "
            f"{error.response.status_code}." + uncertain
        ) from None
    except requests.exceptions.RequestException:
        raise RuntimeError(
            "FHIR Practitioner request failed. Check the server configuration."
            + uncertain
        ) from None

    try:
        result = response.json()
    except ValueError:
        raise RuntimeError(
            "FHIR server returned invalid JSON for Practitioner request." + uncertain
        ) from None
    if not isinstance(result, dict):
        raise RuntimeError(
            "FHIR server did not return a JSON resource object." + uncertain
        )
    return result


def get_practitioner(practitioner_id):
    """Return a Practitioner only if its ID and exact project tag match."""
    if (
        not isinstance(practitioner_id, str)
        or not re.fullmatch(r"[A-Za-z0-9.-]{1,64}", practitioner_id)
    ):
        raise ValueError(
            "Practitioner ID must contain 1–64 letters, digits, hyphens, or periods."
        )
    resource = _request_practitioner_json(
        "GET", f"Practitioner/{quote(practitioner_id, safe='')}"
    )
    if resource.get("resourceType") != "Practitioner" or resource.get("id") != practitioner_id:
        raise RuntimeError("FHIR server did not return the requested Practitioner.")
    if not has_project_tag(resource):
        raise RuntimeError("Practitioner does not have the configured project tag.")
    return resource


def search_practitioners(count=20):
    """Return one search Bundle page containing only project-tagged Practitioners.

    Retained entries are unchanged. Server total and links are preserved; total
    is not a locally verified count. Subsequent pages require local tag checks.
    """
    if isinstance(count, bool) or not isinstance(count, int) or count < 1:
        raise ValueError("Practitioner search count must be a positive integer.")
    bundle = _request_practitioner_json(
        "GET", "Practitioner",
        params={"_tag": f"{PROJECT_TAG_SYSTEM}|{PROJECT_TAG_CODE}", "_count": count},
    )
    if bundle.get("resourceType") != "Bundle" or bundle.get("type") != "searchset":
        raise RuntimeError("FHIR server did not return a Practitioner search Bundle.")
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
            and resource.get("resourceType") == "Practitioner"
            and has_project_tag(resource)
        ):
            filtered_entries.append(entry)
    filtered_bundle = bundle.copy()
    filtered_bundle["entry"] = filtered_entries
    return filtered_bundle


def update_practitioner(practitioner_id, name):
    """Replace the name of a verified project Practitioner, preserving other fields."""
    if (
        not isinstance(practitioner_id, str)
        or not re.fullmatch(r"[A-Za-z0-9.-]{1,64}", practitioner_id)
    ):
        raise ValueError(
            "Practitioner ID must contain 1–64 letters, digits, hyphens, or periods."
        )
    if not isinstance(name, str) or not name.strip():
        raise ValueError("Practitioner name must be a non-empty string.")

    practitioner = deepcopy(get_practitioner(practitioner_id))
    practitioner["name"] = [{"text": name.strip()}]
    headers = {
        "Content-Type": "application/fhir+json",
        "Accept": "application/fhir+json",
        "Prefer": "return=representation",
    }
    version_id = practitioner.get("meta", {}).get("versionId")
    if version_id is not None:
        if (
            not isinstance(version_id, str)
            or not re.fullmatch(r"[A-Za-z0-9.-]{1,64}", version_id)
        ):
            raise RuntimeError("Practitioner has an invalid version ID; update refused.")
        headers["If-Match"] = f'W/"{version_id}"'

    try:
        response = requests.put(
            f"{FHIR_BASE_URL.rstrip('/')}/Practitioner/{quote(practitioner_id, safe='')}",
            json=practitioner,
            headers=headers,
            timeout=15,
        )
        response.raise_for_status()
    except requests.exceptions.Timeout:
        raise RuntimeError(
            "FHIR Practitioner update request timed out. "
            "The update may already have succeeded; check before retrying."
        ) from None
    except requests.exceptions.ConnectionError:
        raise RuntimeError(
            "FHIR Practitioner update request had a connection failure. "
            "The update may already have succeeded; check before retrying."
        ) from None
    except requests.exceptions.HTTPError as error:
        status = error.response.status_code
        if status in (409, 412):
            raise RuntimeError(
                f"FHIR Practitioner update conflict (HTTP {status}). "
                "Fetch and review the latest Practitioner before retrying."
            ) from None
        raise RuntimeError(
            f"FHIR Practitioner update request failed with HTTP status {status}. "
            "If the outcome is uncertain, check before retrying."
        ) from None
    except requests.exceptions.RequestException:
        raise RuntimeError(
            "FHIR Practitioner update request failed. "
            "The update may already have succeeded; check before retrying."
        ) from None

    try:
        resource = response.json()
    except ValueError:
        raise RuntimeError(
            "FHIR server returned invalid JSON after Practitioner update. "
            "The update may already have succeeded; check before retrying."
        ) from None
    if (
        not isinstance(resource, dict)
        or resource.get("resourceType") != "Practitioner"
        or resource.get("id") != practitioner_id
        or not has_project_tag(resource)
    ):
        raise RuntimeError(
            "FHIR server did not return the updated Practitioner with the requested "
            "ID and configured project tag. "
            "The update may already have succeeded; check before retrying."
        )
    return resource


def create_practitioner(name):
    """Create a synthetic project Practitioner without splitting their name."""
    if not isinstance(name, str) or not name.strip():
        raise ValueError("Practitioner name must be a non-empty string.")
    practitioner = {
        "resourceType": "Practitioner",
        "active": True,
        "name": [{"text": name.strip()}],
        "meta": {"tag": [{"system": PROJECT_TAG_SYSTEM, "code": PROJECT_TAG_CODE}]},
    }
    resource = _request_practitioner_json("POST", "Practitioner", resource=practitioner)
    if (
        resource.get("resourceType") != "Practitioner"
        or not isinstance(resource.get("id"), str)
        or not re.fullmatch(r"[A-Za-z0-9.-]{1,64}", resource["id"])
        or not has_project_tag(resource)
    ):
        raise RuntimeError(
            "FHIR server did not return a Practitioner with a valid assigned ID "
            "and configured project tag. The Practitioner may already have been "
            "created; check before retrying."
        )
    return resource
