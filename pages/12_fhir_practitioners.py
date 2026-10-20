import streamlit as st

from db.fhir_practitioner import (
    search_practitioners,
    get_practitioner,
    create_practitioner,
    update_practitioner,
)
from db.fhir_practitioner_role import (
    search_practitioner_roles,
    create_practitioner_role,
)
from db.fhir_organization import search_project_organizations


def full_name(practitioner):
    return "; ".join(
        name.get("text")
        or " ".join(name.get("given", []) + [name.get("family", "")]).strip()
        for name in practitioner.get("name", [])
    ) or "Not specified"


def load_bundle(key, loader):
    """Cache successful reads and failures until explicitly refreshed."""
    if key not in st.session_state:
        try:
            st.session_state[key] = {"bundle": loader()}
        except (ValueError, RuntimeError) as error:
            st.session_state[key] = {"error": str(error)}
    result = st.session_state[key]
    if "error" in result:
        st.error(result["error"])
        return None
    return result["bundle"]


def clear_affiliation():
    st.session_state.pop("fhir_practitioner_affiliation", None)


def clear_update_preview():
    st.session_state.pop("fhir_practitioner_update_preview", None)
    st.session_state.pop("fhir_practitioner_update_name", None)


st.title("FHIR Practitioners (Doctors)")
st.warning(
    "The KTH FHIR Server is shared. Create or modify only your own synthetic "
    "project resources. Project tags are not access control or proof of ownership."
)

list_container = st.container()
st.divider()
st.subheader("Create Practitioner")

with st.form("fhir_practitioner_create"):
    name = st.text_input("Full name (required)")
    submitted = st.form_submit_button("Create Practitioner")

if submitted:
    if not name.strip():
        st.error("Please enter a non-whitespace full name.")
    else:
        try:
            created = create_practitioner(name.strip())
            st.session_state.pop("fhir_practitioner_page_list", None)
            st.success(f"Practitioner created. ID: {created['id']}")
        except (ValueError, RuntimeError) as error:
            st.error(str(error))

st.divider()
st.subheader("Update Practitioner")
update_id = st.text_input(
    "Exact Practitioner FHIR ID to update",
    key="fhir_practitioner_update_id",
    on_change=clear_update_preview,
)
update_preview = st.session_state.get("fhir_practitioner_update_preview")
if update_preview is not None and update_preview["id"] != update_id:
    clear_update_preview()

if st.button("Preview / Load Practitioner"):
    clear_update_preview()
    try:
        loaded = get_practitioner(update_id)
        st.session_state["fhir_practitioner_update_preview"] = loaded
        st.session_state["fhir_practitioner_update_name"] = full_name(loaded)
    except (ValueError, RuntimeError) as error:
        st.error(str(error))

update_preview = st.session_state.get("fhir_practitioner_update_preview")
if update_preview is not None and update_preview["id"] == update_id:
    st.write("**Loaded Practitioner ID:**", update_preview["id"])
    st.write("**Current full name:**", full_name(update_preview))
    with st.form("fhir_practitioner_update"):
        update_name = st.text_input(
            "New full name", key="fhir_practitioner_update_name"
        )
        update_submitted = st.form_submit_button("Update Previewed Practitioner")

    if update_submitted:
        if not update_name.strip():
            st.error("Please enter a non-whitespace full name.")
        else:
            try:
                updated = update_practitioner(update_preview["id"], update_name.strip())
                st.session_state.pop("fhir_practitioner_page_list", None)
                st.session_state.pop("fhir_practitioner_update_preview", None)
                clear_affiliation()
                st.success(f"Practitioner updated. ID: {updated['id']}")
                st.info("Load the Practitioner again before making another update.")
            except (ValueError, RuntimeError) as error:
                st.error(str(error))

with list_container:
    st.subheader("Practitioner List")
    st.caption(
        "Shows one page of up to 20 project Practitioners and up to 20 project "
        "roles. Clinic references may be incomplete when more roles exist."
    )
    if st.button("Refresh Practitioner List and Affiliations"):
        for key in (
            "fhir_practitioner_page_list",
            "fhir_practitioner_page_roles",
            "fhir_practitioner_page_organizations",
            "fhir_practitioner_affiliation",
        ):
            st.session_state.pop(key, None)

    practitioners_bundle = load_bundle(
        "fhir_practitioner_page_list", search_practitioners
    )
    roles_bundle = load_bundle(
        "fhir_practitioner_page_roles", search_practitioner_roles
    )
    organizations_bundle = load_bundle(
        "fhir_practitioner_page_organizations", search_project_organizations
    )
    organizations = {
        f"Organization/{entry['resource']['id']}": entry["resource"]
        for entry in (organizations_bundle or {}).get("entry", [])
    }
    roles = [entry["resource"] for entry in (roles_bundle or {}).get("entry", [])]
    practitioners = [
        entry["resource"]
        for entry in (practitioners_bundle or {}).get("entry", [])
    ]
    if practitioners:
        rows = []
        for practitioner in practitioners:
            references = sorted({
                role["organization"]["reference"]
                for role in roles
                if role["practitioner"]["reference"] == f"Practitioner/{practitioner['id']}"
            })
            rows.append({
                "FHIR ID": practitioner["id"],
                "Full name": full_name(practitioner),
                "Active": str(practitioner.get("active", "Not specified")),
                "Clinic references": (
                    ", ".join(references) if references else
                    "Not found in loaded page" if roles_bundle is not None else
                    "Unavailable"
                ),
            })
        st.dataframe(rows, use_container_width=True, hide_index=True)
    elif practitioners_bundle is not None:
        st.info("No project-tagged Practitioners found.")

st.divider()
st.subheader("Create Practitioner Affiliation")
practitioner_options = {
    practitioner["id"]: full_name(practitioner)
    for practitioner in practitioners
}
clinic_options = {
    organization["id"]: organization.get("name") or "Unnamed Organization"
    for organization in organizations.values()
}
st.caption(
    "Select both resources from the loaded project lists. Refresh the lists "
    "above if needed. An existing affiliation, including an inactive one, "
    "will prevent duplicate creation."
)

with st.form("fhir_practitioner_create_affiliation"):
    selected_practitioner = st.selectbox(
        "Practitioner",
        [None] + list(practitioner_options),
        format_func=lambda resource_id: (
            "Select a Practitioner" if resource_id is None
            else f"{practitioner_options[resource_id]} ({resource_id})"
        ),
    )
    selected_clinic = st.selectbox(
        "Clinic",
        [None] + list(clinic_options),
        format_func=lambda resource_id: (
            "Select a Clinic" if resource_id is None
            else f"{clinic_options[resource_id]} ({resource_id})"
        ),
    )
    affiliation_submitted = st.form_submit_button(
        "Create Practitioner Affiliation",
        disabled=not practitioner_options or not clinic_options,
    )

if affiliation_submitted:
    try:
        if (
            selected_practitioner not in practitioner_options
            or selected_clinic not in clinic_options
        ):
            raise ValueError("Explicitly select both a project Practitioner and Clinic.")

        existing = search_practitioner_roles(practitioner_id=selected_practitioner)
        entries = existing.get("entry", [])
        links = existing.get("link", [])
        total = existing.get("total")
        if (
            existing.get("resourceType") != "Bundle"
            or existing.get("type") != "searchset"
            or not isinstance(entries, list)
            or not isinstance(links, list)
            or any(not isinstance(link, dict) for link in links)
            or any(link.get("relation") == "next" for link in links)
            or isinstance(total, bool)
            or not isinstance(total, int)
            or total < 0
            or total != len(entries)
        ):
            raise RuntimeError(
                "Affiliation creation refused: role search completeness could not "
                "be verified. Pagination, missing totals, or filtered entries "
                "prevent a reliable duplicate check."
            )

        for entry in entries:
            role = entry.get("resource", {})
            if (
                role.get("resourceType") != "PractitionerRole"
                or role.get("practitioner", {}).get("reference")
                != f"Practitioner/{selected_practitioner}"
            ):
                raise RuntimeError(
                    "Affiliation creation refused: unexpected role search results."
                )
            if role.get("organization", {}).get("reference") == f"Organization/{selected_clinic}":
                raise ValueError(
                    "A project affiliation already exists for this Practitioner "
                    "and Clinic. No new role was created."
                )

        created_role = create_practitioner_role(selected_practitioner, selected_clinic)
        st.session_state.pop("fhir_practitioner_page_roles", None)
        clear_affiliation()
        st.success(f"PractitionerRole created. ID: {created_role['id']}")
        st.write("**Practitioner:**", created_role["practitioner"]["reference"])
        st.write("**Clinic:**", created_role["organization"]["reference"])
        st.info("Refresh the Practitioner List to display the new affiliation.")
    except (ValueError, RuntimeError) as error:
        st.error(str(error))

st.divider()
st.subheader("Read-only Practitioner Affiliations")
st.caption(
    "Enter the exact Practitioner ID. Lookup verifies the project Practitioner "
    "and reads its project-tagged roles; no roles are created or changed."
)
practitioner_id = st.text_input(
    "FHIR Practitioner ID", key="fhir_practitioner_affiliation_id",
    on_change=clear_affiliation,
)
saved = st.session_state.get("fhir_practitioner_affiliation")
if saved is not None and saved["id"] != practitioner_id:
    clear_affiliation()

if st.button("Load Practitioner Affiliations"):
    clear_affiliation()
    try:
        practitioner = get_practitioner(practitioner_id)
        bundle = search_practitioner_roles(practitioner_id=practitioner_id)
        st.session_state["fhir_practitioner_affiliation"] = {
            "id": practitioner_id, "practitioner": practitioner, "bundle": bundle,
        }
    except (ValueError, RuntimeError) as error:
        st.error(str(error))

saved = st.session_state.get("fhir_practitioner_affiliation")
if saved is not None and saved["id"] == practitioner_id:
    st.write("**Practitioner:**", full_name(saved["practitioner"]))
    st.write("**FHIR ID:**", saved["id"])
    affiliation_rows = []
    for entry in saved["bundle"].get("entry", []):
        role = entry["resource"]
        reference = role["organization"]["reference"]
        organization = organizations.get(reference)
        affiliation_rows.append({
            "PractitionerRole ID": role["id"],
            "Clinic reference": reference,
            "Clinic name": (
                organization.get("name", "Not specified") if organization
                else "Not verified in loaded project Organization page"
            ),
            "Role active": str(role.get("active", "Not specified")),
        })
    if affiliation_rows:
        st.dataframe(affiliation_rows, use_container_width=True, hide_index=True)
    else:
        st.info("No project affiliations found in this search page.")
    st.caption(
        "One page of up to 20 roles. Names are resolved only from loaded "
        "project-tagged Organizations; a role tag does not verify its target's tag."
    )
