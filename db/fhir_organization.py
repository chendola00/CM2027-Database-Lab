from urllib.parse import quote

import requests

from db.fhir_connection import FHIR_BASE_URL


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


def create_organization(name):
    """Create an Organization and return the server-assigned resource."""
    if not isinstance(name, str) or not name.strip():
        raise ValueError("Organization name must be a non-empty string.")

    organization = {
        "resourceType": "Organization",
        "active": True,
        "name": name,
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
    ):
        raise RuntimeError(
            "FHIR server did not return an Organization with an assigned ID. "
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
