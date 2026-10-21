import re
from collections import Counter

import streamlit as st

from db.ducklake_storage import DuckLakeStorage, DEFAULT_DIRECTORY
from db.fhir_mirror import collect_project_resources, RESOURCE_TYPES


def reference_id(resource, field, resource_type):
    reference = resource.get(field)
    if not isinstance(reference, dict):
        return "Not assigned"
    value = reference.get("reference")
    if not isinstance(value, str):
        return "Not assigned"
    match = re.fullmatch(rf"{resource_type}/([A-Za-z0-9.-]{{1,64}})", value)
    return match.group(1) if match else "Unresolved reference"


def object_value(value):
    return value if isinstance(value, dict) else {}


def list_value(value):
    return value if isinstance(value, list) else []


def coding(resource, field, system):
    return [item.get("code") for item in list_value(object_value(resource.get(field)).get("coding"))
            if isinstance(item, dict) and item.get("system") == system and isinstance(item.get("code"), str)]


def report(rows, empty):
    if rows:
        st.dataframe(rows, use_container_width=True, hide_index=True)
    else:
        st.info(empty)


def relationship_rows(resources, source_type, field, target_type, identities):
    rows = []
    for resource in resources:
        if resource.get("resourceType") != source_type:
            continue
        values = resource.get(field)
        values = values if isinstance(values, list) else [values]
        for value in values or [None]:
            target = reference_id({"target": value}, "target", target_type)
            rows.append({"Source type": source_type, "Source ID": resource.get("id", "Unavailable"),
                         "Relationship": field, "Target type": target_type, "Target ID": target,
                         "Resolution": "Not assigned" if target == "Not assigned" else
                         "Resolved" if (target_type, target) in identities else "Unresolved"})
    return rows


st.title("DuckLake Reports")
st.info(
    "Local analytical mirror of the KTH HAPI FHIR server. HAPI remains the "
    "primary operational FHIR database. Reports show the last successful local "
    "snapshot and may be out of date."
)
st.caption(
    "Sync reads only this project's tagged FHIR resources and replaces the local "
    "mirror transactionally. It does not modify HAPI resources."
)

storage = DuckLakeStorage(DEFAULT_DIRECTORY)
if st.button("Sync FHIR to DuckLake"):
    try:
        with st.spinner("Collecting project resources and refreshing DuckLake..."):
            collection = collect_project_resources(count=20, max_pages=100)
            storage.refresh_from_collection(collection)
        st.success("FHIR collection and DuckLake refresh completed successfully.")
    except Exception:
        # Backend/SQL exceptions can contain values or URLs. Do not expose them.
        st.error(
            "Sync failed during collection or local storage. No successful "
            "refresh was recorded; the previous committed mirror is preserved."
        )

try:
    storage.initialize()
    last_sync = storage.last_successful_refresh()
    resources = storage.query_resources()
except Exception:
    st.error("The local DuckLake mirror could not be opened. Check local storage and extension setup.")
else:
    st.subheader("Mirror Status")
    if last_sync is None:
        st.info("No successful sync yet. Click Sync FHIR to DuckLake to populate the mirror.")
    else:
        st.write("**Last successful sync (UTC):**", last_sync["completed_at"])
        schema = last_sync.get("schema_version", 1)
        collected = last_sync.get("collected_resource_types")
        if not isinstance(collected, list):
            collected = list(last_sync.get("resource_counts", {})) or list(RESOURCE_TYPES[:4])
        st.write("**Schema version:**", schema)
        st.write("**Collected resource types:**", ", ".join(collected))
        if schema == 1:
            st.info("Legacy four-type sync: the four newer resource types were not collected. Zero counts do not imply absence on HAPI.")
        elif set(collected) == set(RESOURCE_TYPES):
            st.caption("Eight-type sync. DocumentReference records contain metadata only, never document content.")
        else:
            st.warning("Sync scope is partial or unknown; counts apply only to the recorded resource types.")
    st.metric("Total resources", len(resources))
    counts = {kind: sum(item["resourceType"] == kind for item in resources) for kind in RESOURCE_TYPES}
    st.dataframe(
        [{"Resource type": kind, "Count": count} for kind, count in counts.items()],
        use_container_width=True, hide_index=True,
    )

    st.subheader("Resource Overview")
    if resources:
        st.dataframe(
            [{"resource_type": item["resourceType"], "resource_id": item["id"],
              "version_id": object_value(item.get("meta")).get("versionId", "Not specified")}
             for item in resources],
            use_container_width=True, hide_index=True,
        )
    else:
        st.info("No resources in the local mirror.")

    organization_ids = {item["id"] for item in resources if item["resourceType"] == "Organization"}
    practitioner_ids = {item["id"] for item in resources if item["resourceType"] == "Practitioner"}
    st.subheader("Patient → Organization")
    patients = [item for item in resources if item["resourceType"] == "Patient"]
    if patients:
        rows = []
        for patient in patients:
            organization_id = reference_id(patient, "managingOrganization", "Organization")
            rows.append({"Patient ID": patient["id"], "Organization ID": organization_id,
                         "Organization in mirror": organization_id in organization_ids})
        st.dataframe(rows, use_container_width=True, hide_index=True)
    else:
        st.info("No Patients in the local mirror.")

    st.subheader("Practitioner → Organization")
    roles = [item for item in resources if item["resourceType"] == "PractitionerRole"]
    if roles:
        rows = []
        for role in roles:
            practitioner_id = reference_id(role, "practitioner", "Practitioner")
            organization_id = reference_id(role, "organization", "Organization")
            rows.append({"PractitionerRole ID": role["id"], "Practitioner ID": practitioner_id,
                         "Organization ID": organization_id,
                         "Practitioner in mirror": practitioner_id in practitioner_ids,
                         "Organization in mirror": organization_id in organization_ids})
        st.dataframe(rows, use_container_width=True, hide_index=True)
    else:
        st.info("No PractitionerRoles in the local mirror.")
    st.caption("Relationships come only from saved references; missing targets are not fetched or inferred.")

    st.subheader("Appointments by Status")
    appointments = [r for r in resources if r.get("resourceType") == "Appointment"]
    totals = Counter(r.get("status") or "Not specified" for r in appointments)
    report([{"Status": status, "Count": count} for status, count in sorted(totals.items())], "No Appointments in this mirror.")

    st.subheader("Heart-rate Observations")
    observations = [r for r in resources if r.get("resourceType") == "Observation"]
    heart_rates = []
    for resource in observations:
        if "8867-4" not in coding(resource, "code", "http://loinc.org"):
            continue
        quantity = object_value(resource.get("valueQuantity"))
        heart_rates.append({"Observation ID": resource.get("id", "Unavailable"),
                            "Status": resource.get("status", "Not specified"),
                            "Effective time": resource.get("effectiveDateTime", "Not specified"),
                            "Heart rate": quantity.get("value"), "UCUM code": quantity.get("code", "Not specified"),
                            "Unit system": quantity.get("system", "Not specified")})
    report(heart_rates, "No coded heart-rate Observations in this mirror.")

    st.subheader("Conditions by ICD-10 Code and Clinical Status")
    diagnoses = Counter()
    for resource in resources:
        if resource.get("resourceType") != "Condition":
            continue
        codes = coding(resource, "code", "http://hl7.org/fhir/sid/icd-10") or ["Not specified"]
        statuses = coding(resource, "clinicalStatus", "http://terminology.hl7.org/CodeSystem/condition-clinical") or ["Not specified"]
        diagnoses[(", ".join(sorted(set(codes))), ", ".join(sorted(set(statuses))))] += 1
    report([{"ICD-10 Code": key[0], "Clinical Status": key[1], "Count": value}
            for key, value in sorted(diagnoses.items())], "No Conditions in this mirror.")

    st.subheader("Document Metadata by MIME Type")
    documents = [r for r in resources if r.get("resourceType") == "DocumentReference"]
    document_totals = {}
    for resource in documents:
        # Read only approved scalar metadata, never attachment.data or raw JSON.
        contents = list_value(resource.get("content"))
        attachment = object_value(object_value(contents[0]).get("attachment")) if contents else {}
        mime = attachment.get("contentType") or "Not specified"
        count, size, unknown = document_totals.get(mime, (0, 0, 0))
        amount = attachment.get("size")
        valid_size = type(amount) is int and amount >= 0
        document_totals[mime] = (count + 1, size + (amount if valid_size else 0), unknown + (not valid_size))
    report([{"MIME type": mime, "Documents": count, "Total known original bytes": size, "Unknown sizes": unknown}
            for mime, (count, size, unknown) in sorted(document_totals.items())], "No DocumentReference metadata in this mirror.")

    st.subheader("Clinical Resource Relationships")
    identities = {(r.get("resourceType"), r.get("id")) for r in resources}
    links = []
    for resource in appointments:
        participants = list_value(resource.get("participant"))
        for participant in participants or [None]:
            actor = object_value(object_value(participant).get("actor"))
            reference = actor.get("reference", "")
            kind = reference.split("/", 1)[0] if isinstance(reference, str) else "Unknown"
            target = reference_id({"target": actor}, "target", kind) if kind in ("Patient", "Practitioner") else "Unresolved reference"
            links.append({"Source type": "Appointment", "Source ID": resource.get("id", "Unavailable"),
                          "Relationship": "participant", "Target type": kind or "Unknown", "Target ID": target,
                          "Resolution": "Resolved" if (kind, target) in identities else "Unresolved"})
    for kind, field, target_type in (
        ("Observation", "subject", "Patient"), ("Observation", "performer", "Practitioner"),
        ("Condition", "subject", "Patient"), ("Condition", "recorder", "Practitioner"),
        ("DocumentReference", "subject", "Patient"), ("DocumentReference", "author", "Practitioner"),
    ):
        links.extend(relationship_rows(resources, kind, field, target_type, identities))
    for resource in documents:
        related = object_value(resource.get("context")).get("related")
        temporary = {"resourceType": "DocumentReference", "id": resource.get("id"), "related": related}
        links.extend(relationship_rows([temporary], "DocumentReference", "related", "Observation", identities))
    report(links, "No clinical resource relationships in this mirror.")
    st.caption("Not assigned means no saved reference. Unresolved means the saved reference is unsupported or its target is absent from this mirror. No additional HAPI requests are made.")
