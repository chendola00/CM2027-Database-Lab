"""Stable synthetic-project tagging shared by future FHIR resources.

Tags identify project data; they are not access control or proof of ownership.
"""

PROJECT_TAG_SYSTEM = "urn:kth:cm2027:lab3:synthetic-project"
PROJECT_TAG_CODE = "31580584-793b-4f2b-8904-51237a28a45e"


def has_project_tag(resource):
    """Return whether a resource has the exact configured system/code pair."""
    if not isinstance(resource, dict):
        return False

    meta = resource.get("meta")
    if not isinstance(meta, dict):
        return False

    tags = meta.get("tag")
    if not isinstance(tags, list):
        return False

    return any(
        isinstance(tag, dict)
        and tag.get("system") == PROJECT_TAG_SYSTEM
        and tag.get("code") == PROJECT_TAG_CODE
        for tag in tags
    )
