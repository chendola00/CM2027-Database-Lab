import re

import streamlit as st

from db.fhir_organization import (
    search_organizations,
    create_organization,
    update_organization,
    delete_organization,
    get_organization,
)


st.title("FHIR Organizations (Clinics)")
st.warning(
    "These operations affect the shared KTH HAPI FHIR Server. "
    "Create synthetic test data and update or delete only your own resources."
)

# Render the list after handling forms so successful changes appear immediately.
organization_list = st.container()

st.divider()
st.subheader("Create Organization")

with st.form("fhir_create_organization"):
    create_name = st.text_input("Organization name")
    create_submitted = st.form_submit_button("Create Organization")

if create_submitted:
    try:
        organization = create_organization(create_name)
        st.success(f"Organization created. ID: {organization['id']}")
    except (ValueError, RuntimeError) as error:
        st.error(str(error))

st.divider()
st.subheader("Update Organization Name")

with st.form("fhir_update_organization"):
    update_id = st.text_input("Organization ID")
    update_name = st.text_input("New organization name")
    update_submitted = st.form_submit_button("Update Organization")

if update_submitted:
    try:
        organization = update_organization(update_id.strip(), update_name)
        st.success(f"Organization updated. ID: {organization['id']}")
    except (ValueError, RuntimeError) as error:
        st.error(str(error))

st.divider()
st.subheader("Delete Organization")

st.warning(
    "This is a shared school FHIR Server. Delete only your own synthetic "
    "resources. Previewing a resource is not proof of ownership."
)


def clear_delete_preview():
    st.session_state.pop("fhir_delete_preview", None)
    st.session_state["fhir_delete_confirm"] = False


delete_id = st.text_input(
    "Organization resource ID to delete (not its name)",
    key="fhir_delete_id",
    on_change=clear_delete_preview,
)

preview = st.session_state.get("fhir_delete_preview")
if preview is not None and preview.get("id") != delete_id:
    clear_delete_preview()

if st.button("Preview Organization"):
    clear_delete_preview()
    if not re.fullmatch(r"[A-Za-z0-9.-]{1,64}", delete_id):
        st.error(
            "Enter a resource ID, not an Organization name: 1–64 letters, "
            "digits, hyphens, or periods, with no spaces."
        )
    else:
        try:
            organization = get_organization(delete_id)
            if (
                organization.get("resourceType") != "Organization"
                or organization.get("id") != delete_id
            ):
                raise RuntimeError(
                    "The server did not return the requested Organization."
                )
            st.session_state["fhir_delete_preview"] = organization
        except (ValueError, RuntimeError) as error:
            st.error(str(error))

preview = st.session_state.get("fhir_delete_preview")
if preview is not None and preview["id"] == delete_id:
    st.write("**Resource ID:**", preview["id"])
    st.write("**Name:**", preview.get("name", "Not specified"))

    confirm_delete = st.checkbox(
        f"I confirm that Organization {preview['id']} is my own synthetic "
        "resource and I want to delete it.",
        key="fhir_delete_confirm",
    )

    if st.button("Delete Previewed Organization", disabled=not confirm_delete):
        if confirm_delete and preview["id"] == delete_id:
            try:
                if delete_organization(preview["id"]):
                    st.session_state.pop("fhir_delete_preview", None)
                    st.success(f"Organization deleted. ID: {preview['id']}")
            except (ValueError, RuntimeError) as error:
                st.error(str(error))

with organization_list:
    st.subheader("Organization List")
    st.caption(
        "Shows up to 20 search entries from the shared server, "
        "including resources belonging to other students."
    )
    st.button("Refresh list")

    try:
        bundle = search_organizations()
        organizations = [
            entry["resource"]
            for entry in bundle.get("entry", [])
            if entry.get("resource", {}).get("resourceType") == "Organization"
        ]

        if organizations:
            st.dataframe(
                [
                    {
                        "ID": organization.get("id", ""),
                        "Name": organization.get("name", ""),
                        "Active": (
                            str(organization["active"])
                            if "active" in organization
                            else "Not specified"
                        ),
                    }
                    for organization in organizations
                ],
                use_container_width=True,
                hide_index=True,
            )
        else:
            st.info("No Organizations found.")
    except (ValueError, RuntimeError) as error:
        st.error(str(error))
