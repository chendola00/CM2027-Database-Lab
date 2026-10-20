import re
from urllib.parse import quote

import requests

from db.fhir_connection import FHIR_BASE_URL, get_fhir_metadata
from db.fhir_project import PROJECT_TAG_SYSTEM, PROJECT_TAG_CODE, has_project_tag


def _get_organization_json(path, params=None):
    try:
        response = requests.get(
            f"{FHIR_BASE_URL.rstrip('/')}/{path}",
            params=params,
            headers={"Accept": "application/fhir+json"},
            timeout=15,
        )
        response.raise_for_status()
    except requests.exceptions.Timeout:
        raise RuntimeError(
            "FHIR Organization request timed out."
        ) from None
    except requests.exceptions.ConnectionError:
        raise RuntimeError(
            "Could not connect to the FHIR server."
        ) from None
    except requests.exceptions.HTTPError as error:
        raise RuntimeError(
            "FHIR Organization request failed with HTTP status "
            f"{error.response.status_code}."
        ) from None
    except requests.exceptions.RequestException:
        raise RuntimeError(
            "FHIR Organization request failed. Check the server configuration."
        ) from None

    try:
        resource = response.json()
    except ValueError:
        raise RuntimeError(
            "FHIR server returned invalid JSON for Organization request."
        ) from None

    if not isinstance(resource, dict):
        raise RuntimeError(
            "FHIR server returned JSON that is not a resource object."
        )

    return resource


def get_organization(organization_id):
    """Return an Organization resource by its ID."""
    encoded_id = quote(str(organization_id), safe="")
    return _get_organization_json(f"Organization/{encoded_id}")


def search_organizations(name=None, count=20):
    """Return the search Bundle for Organization resources."""
    params = {"_count": count}

    if name is not None:
        params["name"] = name

    return _get_organization_json("Organization", params=params)


def get_project_organization(organization_id):
    """Return an Organization only when its ID and exact project tag match."""
    if (
        not isinstance(organization_id, str)
        or not re.fullmatch(r"[A-Za-z0-9.-]{1,64}", organization_id)
    ):
        raise ValueError(
            "Organization ID must contain 1–64 letters, digits, hyphens, or periods."
        )
    resource = get_organization(organization_id)
    if (
        resource.get("resourceType") != "Organization"
        or resource.get("id") != organization_id
    ):
        raise RuntimeError("FHIR server did not return the requested Organization.")
    if not has_project_tag(resource):
        raise RuntimeError("Organization does not have the configured project tag.")
    return resource


def search_project_organizations(count=20):
    """Check advertised _tag support, then return one locally filtered page.

    Performs GET /metadata on each call before searching. Refuses search when
    Organization _tag support is not advertised. Bundle total and pagination
    links remain server metadata; subsequent pages need the same local checks.
    """
    if isinstance(count, bool) or not isinstance(count, int) or count < 1:
        raise ValueError("Organization search count must be a positive integer.")

    metadata = get_fhir_metadata()
    if not isinstance(metadata, dict) or metadata.get("resourceType") != "CapabilityStatement":
        raise RuntimeError("FHIR server did not return a CapabilityStatement.")

    tag_supported = False
    for rest in metadata.get("rest", []):
        if rest.get("mode") != "server":
            continue
        for resource in rest.get("resource", []):
            if resource.get("type") != "Organization":
                continue
            parameters = resource.get("searchParam", []) + rest.get("searchParam", [])
            if any(
                parameter.get("name") == "_tag"
                and parameter.get("type") == "token"
                for parameter in parameters
            ):
                tag_supported = True

    if not tag_supported:
        raise RuntimeError(
            "Organization _tag search support is not advertised. "
            "Project-scoped search was not executed."
        )

    bundle = _get_organization_json(
        "Organization",
        params={"_tag": f"{PROJECT_TAG_SYSTEM}|{PROJECT_TAG_CODE}", "_count": count},
    )
    if bundle.get("resourceType") != "Bundle" or bundle.get("type") != "searchset":
        raise RuntimeError("FHIR server did not return an Organization search Bundle.")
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
            and resource.get("resourceType") == "Organization"
            and has_project_tag(resource)
        ):
            filtered_entries.append(entry)
    filtered_bundle = bundle.copy()
    filtered_bundle["entry"] = filtered_entries
    return filtered_bundle


def create_organization(name):
    """Create an Organization and return the server-assigned resource."""
    if not isinstance(name, str) or not name.strip():
        raise ValueError("Organization name must be a non-empty string.")

    organization = {
        "resourceType": "Organization",
        "active": True,
        "name": name,
        "meta": {
            "tag": [{"system": PROJECT_TAG_SYSTEM, "code": PROJECT_TAG_CODE}]
        },
    }

    try:
        response = requests.post(
            f"{FHIR_BASE_URL.rstrip('/')}/Organization",
            json=organization,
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
            "FHIR Organization create request timed out. "
            "The resource may have been created; check before retrying."
        ) from None
    except requests.exceptions.ConnectionError:
        raise RuntimeError(
            "FHIR Organization create request had a connection failure. "
            "The resource may have been created; check before retrying."
        ) from None
    except requests.exceptions.HTTPError as error:
        raise RuntimeError(
            "FHIR Organization create request failed with HTTP status "
            f"{error.response.status_code}."
        ) from None
    except requests.exceptions.RequestException:
        raise RuntimeError(
            "FHIR Organization create request failed. "
            "Check the server configuration."
        ) from None

    try:
        resource = response.json()
    except ValueError:
        raise RuntimeError(
            "FHIR server returned invalid JSON after Organization creation. "
            "The resource may have been created; check before retrying."
        ) from None

    if (
        not isinstance(resource, dict)
        or resource.get("resourceType") != "Organization"
        or not resource.get("id")
        or not has_project_tag(resource)
    ):
        raise RuntimeError(
            "FHIR server did not return an Organization with an assigned ID "
            "and the configured project tag. "
            "The resource may have been created; check before retrying."
        )

    return resource


def delete_organization(organization_id):
    """Delete an Organization and return True on success."""
    if not isinstance(organization_id, str) or not organization_id.strip():
        raise ValueError("Organization ID must be a non-empty string.")

    encoded_id = quote(organization_id, safe="")

    try:
        response = requests.delete(
            f"{FHIR_BASE_URL.rstrip('/')}/Organization/{encoded_id}",
            headers={"Accept": "application/fhir+json"},
            timeout=15,
        )
        response.raise_for_status()
    except requests.exceptions.Timeout:
        raise RuntimeError(
            "FHIR Organization delete request timed out. "
            "Deletion may already have succeeded; check before retrying."
        ) from None
    except requests.exceptions.ConnectionError:
        raise RuntimeError(
            "FHIR Organization delete request had a connection failure. "
            "Deletion may already have succeeded; check before retrying."
        ) from None
    except requests.exceptions.HTTPError as error:
        raise RuntimeError(
            "FHIR Organization delete request failed with HTTP status "
            f"{error.response.status_code}. "
            "If the server outcome is uncertain, deletion may already "
            "have succeeded; check before retrying."
        ) from None
    except requests.exceptions.RequestException:
        raise RuntimeError(
            "FHIR Organization delete request failed. "
            "Deletion may already have succeeded; check before retrying."
        ) from None

    return True


def update_organization(organization_id, name):
    """Update an existing Organization's name, preserving its other fields."""
    if not isinstance(organization_id, str) or not organization_id.strip():
        raise ValueError("Organization ID must be a non-empty string.")
    if not isinstance(name, str) or not name.strip():
        raise ValueError("Organization name must be a non-empty string.")

    organization = get_organization(organization_id)

    if (
        not isinstance(organization, dict)
        or organization.get("resourceType") != "Organization"
        or organization.get("id") != organization_id
    ):
        raise RuntimeError(
            "FHIR server did not return the requested Organization."
        )

    organization["name"] = name
    encoded_id = quote(organization_id, safe="")

    try:
        response = requests.put(
            f"{FHIR_BASE_URL.rstrip('/')}/Organization/{encoded_id}",
            json=organization,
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
            "FHIR Organization update request timed out. "
            "The update may already have succeeded; check before retrying."
        ) from None
    except requests.exceptions.ConnectionError:
        raise RuntimeError(
            "FHIR Organization update request had a connection failure. "
            "The update may already have succeeded; check before retrying."
        ) from None
    except requests.exceptions.HTTPError as error:
        raise RuntimeError(
            "FHIR Organization update request failed with HTTP status "
            f"{error.response.status_code}."
        ) from None
    except requests.exceptions.RequestException:
        raise RuntimeError(
            "FHIR Organization update request failed. "
            "Check the server configuration."
        ) from None

    try:
        resource = response.json()
    except ValueError:
        raise RuntimeError(
            "FHIR server returned invalid JSON after Organization update. "
            "The update may already have succeeded; check before retrying."
        ) from None

    if (
        not isinstance(resource, dict)
        or resource.get("resourceType") != "Organization"
        or resource.get("id") != organization_id
    ):
        raise RuntimeError(
            "FHIR server did not return the updated Organization "
            "with the requested ID. "
            "The update may already have succeeded; check before retrying."
        )

    return resource
