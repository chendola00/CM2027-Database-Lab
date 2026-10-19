import os

import requests
from dotenv import load_dotenv


load_dotenv()

FHIR_BASE_URL = os.getenv(
    "FHIR_BASE_URL",
    "https://hapi-fhir.app.cloud.cbh.kth.se/fhir/"
)


def get_fhir_metadata():
    """Return the FHIR server's capability statement as JSON."""
    try:
        response = requests.get(
            f"{FHIR_BASE_URL.rstrip('/')}/metadata",
            headers={"Accept": "application/fhir+json"},
            timeout=15,
        )
        response.raise_for_status()
    except requests.exceptions.Timeout:
        raise RuntimeError(
            "FHIR metadata request timed out."
        ) from None
    except requests.exceptions.ConnectionError:
        raise RuntimeError(
            "Could not connect to the FHIR server."
        ) from None
    except requests.exceptions.HTTPError as error:
        raise RuntimeError(
            "FHIR metadata request failed with HTTP status "
            f"{error.response.status_code}."
        ) from None
    except requests.exceptions.RequestException:
        raise RuntimeError(
            "FHIR metadata request failed. Check the server configuration."
        ) from None

    try:
        return response.json()
    except ValueError:
        raise RuntimeError(
            "FHIR server returned invalid JSON for metadata."
        ) from None
