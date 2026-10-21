"""GET-only, all-or-nothing project collection. No storage or write operations.

Ordinary pagination retains explicit resource type and project search scope.
HAPI root cursors are followed only from validated Bundles. Their scope cannot
be independently proven from the URL: we trust the configured HAPI server to
preserve the initial search context and validate every returned resource locally.
Collection is an interval of reads, not a point-in-time server snapshot.
"""

import re
from datetime import datetime, timezone
from urllib.parse import parse_qsl, urlencode, urljoin, urlsplit, urlunsplit

import requests

from db.fhir_connection import FHIR_BASE_URL
from db.fhir_project import PROJECT_TAG_SYSTEM, PROJECT_TAG_CODE, has_project_tag


LEGACY_RESOURCE_TYPES = ("Organization", "Patient", "Practitioner", "PractitionerRole")
RESOURCE_TYPES = LEGACY_RESOURCE_TYPES + ("Appointment", "Observation", "Condition", "DocumentReference")
SCHEMA_VERSION = 2
DOCUMENT_PROJECTION_VERSION = 1
PROJECT_TOKEN = f"{PROJECT_TAG_SYSTEM}|{PROJECT_TAG_CODE}"


def project_document(resource):
    """Allowlisted metadata only; never serialize narrative, extensions or data.

    This is a labelled analytical projection, not a complete FHIR resource.
    Raw inline content may exist transiently in the collector, never in storage.
    """
    from datetime import datetime
    try:
        meta = resource['meta']
        if not has_project_tag(resource) or resource.get('resourceType') != 'DocumentReference':
            raise ValueError()
        identity = resource['id']
        if not isinstance(identity, str) or not re.fullmatch(r'[A-Za-z0-9.-]{1,64}', identity):
            raise ValueError()
        def ref(value, kind):
            value = value['reference']
            if not isinstance(value, str) or not re.fullmatch(rf'{kind}/[A-Za-z0-9.-]{{1,64}}', value):
                raise ValueError()
            return {'reference': value}
        authors = resource['author']
        content = resource['content']
        if not isinstance(authors, list) or len(authors) != 1 or not isinstance(content, list) or len(content) != 1:
            raise ValueError()
        attachment = content[0]['attachment']
        title, mime, size = attachment['title'], attachment['contentType'], attachment['size']
        from db.fhir_document_reference import _filename
        if _filename(title) != title or mime not in ('application/pdf', 'image/png', 'image/jpeg') or type(size) is not int or not 1 <= size <= 1048576:
            raise ValueError()
        status, date = resource['status'], resource['date']
        if status not in ('current', 'superseded', 'entered-in-error') or not isinstance(date, str):
            raise ValueError()
        if datetime.fromisoformat(date.replace('Z', '+00:00')).utcoffset() is None:
            raise ValueError()
        safe_meta = {'tag': [{'system': PROJECT_TAG_SYSTEM, 'code': PROJECT_TAG_CODE}]}
        if 'versionId' in meta:
            if not isinstance(meta['versionId'], str) or not re.fullmatch(r'[A-Za-z0-9.-]{1,64}', meta['versionId']):
                raise ValueError()
            safe_meta['versionId'] = meta['versionId']
        result = {'resourceType': 'DocumentReference', 'id': identity, 'meta': safe_meta,
                  '_mirror_projection': 'document-metadata-v1', 'status': status, 'date': date,
                  'subject': ref(resource['subject'], 'Patient'), 'author': [ref(authors[0], 'Practitioner')],
                  'content': [{'attachment': {'title': title, 'contentType': mime, 'size': size}}]}
        context = resource.get('context', {})
        if not isinstance(context, dict):
            raise ValueError()
        if 'related' in context:
            links = context['related']
            if not isinstance(links, list) or len(links) > 1:
                raise ValueError()
            if links:
                result['context'] = {'related': [ref(links[0], 'Observation')]}
        return result
    except (KeyError, ValueError, TypeError, AttributeError, OverflowError):
        raise RuntimeError('Invalid DocumentReference metadata projection.') from None


def _safe_url(link, current, endpoint, count, allow_hapi_cursor=False):
    if not isinstance(link, str) or not link or any(ord(c) < 33 for c in link):
        raise RuntimeError("Invalid FHIR pagination link.")
    try:
        url = urljoin(current, link)
        target, expected = urlsplit(url), urlsplit(endpoint)
    except ValueError:
        raise RuntimeError("Malformed FHIR pagination URL.") from None
    if (
        target.scheme != expected.scheme
        or target.netloc != expected.netloc
        or target.fragment
        or target.username is not None
    ):
        raise RuntimeError("Unsafe pagination destination or resource type change.")
    pairs = parse_qsl(target.query, keep_blank_values=True)
    params = {}
    for key, value in pairs:
        if key in params:
            raise RuntimeError("Repeated pagination query parameters are refused.")
        params[key] = value
    base = urlsplit(FHIR_BASE_URL)
    root_paths = {base.path.rstrip("/"), base.path.rstrip("/") + "/"}
    if allow_hapi_cursor and target.path in root_paths and "_getpages" in params:
        # HAPI paging fields plus optional standard JSON/pretty formatting.
        allowed = {"_getpages", "_getpagesoffset", "_count", "_bundletype", "_format", "_pretty"}
        if (
            set(params) - allowed
            or not re.fullmatch(r"[A-Za-z0-9_-]{1,512}", params["_getpages"])
            or not re.fullmatch(r"[0-9]{1,12}", params.get("_getpagesoffset", ""))
            or params.get("_count") != str(count)
            or params.get("_bundletype", "searchset") != "searchset"
            or params.get("_format", "json") not in ("json", "application/fhir+json")
            or params.get("_pretty", "false") not in ("true", "false")
        ):
            raise RuntimeError("Invalid HAPI cursor paging parameters.")
        return urlunsplit((target.scheme, target.netloc, target.path,
                           urlencode(sorted(params.items())), ""))
    if target.path != expected.path:
        raise RuntimeError("Unsafe pagination destination or resource type change.")
    allowed = {"_tag", "_count", "_getpages", "_getpagesoffset", "_bundletype"}
    if (
        set(params) - allowed
        or params.get("_tag") != PROJECT_TOKEN
        or params.get("_count") != str(count)
        or ("_bundletype" in params and params["_bundletype"] != "searchset")
    ):
        raise RuntimeError("Pagination changed or omitted the explicit project search scope.")
    if "_getpagesoffset" in params and not re.fullmatch(r"[0-9]+", params["_getpagesoffset"]):
        raise RuntimeError("Invalid pagination offset.")
    return urlunsplit((target.scheme, target.netloc, target.path,
                       urlencode(sorted(params.items())), ""))


def _get_page(url):
    try:
        response = requests.get(
            url, headers={"Accept": "application/fhir+json"},
            timeout=15, allow_redirects=False,
        )
        response.raise_for_status()
    except requests.exceptions.Timeout:
        raise RuntimeError("FHIR collection timed out; no complete collection returned.") from None
    except requests.exceptions.ConnectionError:
        raise RuntimeError("FHIR collection connection failed.") from None
    except requests.exceptions.HTTPError as error:
        raise RuntimeError(f"FHIR collection failed with HTTP {error.response.status_code}.") from None
    except requests.exceptions.RequestException:
        raise RuntimeError("FHIR collection request failed.") from None
    if response.status_code != 200:
        raise RuntimeError("FHIR collection requires HTTP 200; redirects are refused.")
    try:
        page = response.json()
    except ValueError:
        raise RuntimeError("FHIR collection returned invalid JSON.") from None
    if not isinstance(page, dict) or page.get("resourceType") != "Bundle" or page.get("type") != "searchset":
        raise RuntimeError("FHIR collection requires a searchset Bundle.")
    return page


def _collect_type(resource_type, count, max_pages):
    endpoint = f"{FHIR_BASE_URL.rstrip('/')}/{resource_type}"
    url = endpoint + "?" + urlencode({"_tag": PROJECT_TOKEN, "_count": count})
    resources, visited = {}, set()
    expected_total = None
    url = _safe_url(url, endpoint, endpoint, count)
    while url:
        if url in visited or len(visited) >= max_pages:
            raise RuntimeError("Repeated pagination link or collection page limit reached.")
        visited.add(url)
        page = _get_page(url)
        total = page.get("total")
        if total is not None:
            if isinstance(total, bool) or not isinstance(total, int) or total < 0:
                raise RuntimeError("Invalid FHIR Bundle total.")
            if expected_total is not None and expected_total != total:
                raise RuntimeError("FHIR search total changed during collection.")
            expected_total = total
        entries, links = page.get("entry", []), page.get("link", [])
        if not isinstance(entries, list) or not isinstance(links, list):
            raise RuntimeError("Malformed FHIR Bundle entries or links.")
        for entry in entries:
            if not isinstance(entry, dict) or not isinstance(entry.get("resource"), dict):
                raise RuntimeError("Malformed FHIR search entry.")
            if not isinstance(entry.get("search", {}), dict) or entry.get("search", {}).get("mode", "match") != "match":
                raise RuntimeError("Unexpected non-match FHIR search entry.")
            resource = entry["resource"]
            resource_id = resource.get("id")
            if (
                resource.get("resourceType") != resource_type
                or not isinstance(resource_id, str)
                or not re.fullmatch(r"[A-Za-z0-9.-]{1,64}", resource_id)
                or not has_project_tag(resource)
            ):
                raise RuntimeError("Search returned an invalid or foreign-project resource; collection refused.")
            if resource_id in resources and resources[resource_id] != resource:
                raise RuntimeError("Conflicting duplicate FHIR resource or version.")
            resources[resource_id] = resource
        next_links = []
        for link in links:
            if not isinstance(link, dict) or not isinstance(link.get("relation"), str) or not isinstance(link.get("url"), str):
                raise RuntimeError("Malformed FHIR Bundle link.")
            if link["relation"] == "next":
                next_links.append(link["url"])
        if len(next_links) > 1:
            raise RuntimeError("Multiple next links in FHIR Bundle.")
        # Only a next link from the validated page may enter HAPI cursor mode.
        url = _safe_url(next_links[0], url, endpoint, count, allow_hapi_cursor=True) if next_links else None
    if expected_total is not None and expected_total != len(resources):
        raise RuntimeError("Incomplete FHIR collection: unique count differs from advertised total.")
    values = list(resources.values())
    if resource_type == "DocumentReference":
        values = [project_document(resource) for resource in values]
    return values, {"pages": len(visited), "count": len(resources), "advertised_total": expected_total}


def collect_project_resources(count=20, max_pages=1000):
    """Return seven full resource types and allowlisted document projections.

    Any invalid page, foreign resource, unsafe link, conflict, or missing records
    indicated by total raises RuntimeError; no partial result is returned.
    With no advertised total, completion means exhausting the validated chain.
    HAPI base-root cursor links trust the server to preserve search scope;
    local type, identity, and project-tag checks still apply to every page.
    DocumentReference raw JSON is transient only: duplicate detection compares
    original resources before projecting, so conflicting bytes cannot be hidden
    by identical metadata. No raw documents are returned to storage callers.
    """
    for value in (count, max_pages):
        if isinstance(value, bool) or not isinstance(value, int) or value < 1:
            raise ValueError("Count and maximum pages must be positive integers.")
    base = urlsplit(FHIR_BASE_URL)
    if base.scheme not in ("http", "https") or not base.netloc or base.username is not None or base.query or base.fragment:
        raise ValueError("FHIR base URL must be an HTTP(S) endpoint without credentials or query.")
    started = datetime.now(timezone.utc).isoformat()
    resources, statistics = {}, {}
    for resource_type in RESOURCE_TYPES:
        resources[resource_type], statistics[resource_type] = _collect_type(resource_type, count, max_pages)
    return {
        "resources": resources,
        "metadata": {
            "source_base_url": FHIR_BASE_URL.rstrip('/'),
            "project_system": PROJECT_TAG_SYSTEM, "project_code": PROJECT_TAG_CODE,
            "started_at": started, "completed_at": datetime.now(timezone.utc).isoformat(),
            "complete": True, "resource_statistics": statistics,
            "schema_version": SCHEMA_VERSION, "document_projection_version": DOCUMENT_PROJECTION_VERSION,
            "collected_resource_types": list(RESOURCE_TYPES),
        },
    }
