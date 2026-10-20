import re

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
              "version_id": item.get("meta", {}).get("versionId", "Not specified")}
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
