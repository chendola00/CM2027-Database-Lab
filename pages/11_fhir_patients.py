from datetime import date

import streamlit as st

from db.fhir_organization import search_project_organizations
from db.fhir_patient import (
    search_patients,
    get_patient,
    create_patient,
    update_patient,
    delete_patient,
)


def patient_name(patient):
    names = patient.get("name", [])
    return "; ".join(
        name.get("text")
        or " ".join(name.get("given", []) + [name.get("family", "")]).strip()
        for name in names
    ) or "Not specified"


def clear_update_preview():
    st.session_state.pop("fhir_patient_update_preview", None)
    st.session_state.pop("fhir_patient_update_name", None)
    st.session_state.pop("fhir_patient_update_birth", None)


def clear_delete_preview():
    st.session_state.pop("fhir_patient_delete_preview", None)
    st.session_state["fhir_patient_delete_confirm"] = False


def invalidate_patient_list():
    st.session_state.pop("fhir_patient_list", None)


def show_patient(patient):
    st.write("**FHIR ID:**", patient["id"])
    st.write("**Full name:**", patient_name(patient))
    st.write("**Birth date:**", patient.get("birthDate", "Not specified"))


st.title("FHIR Patients")
st.warning(
    "The KTH FHIR Server is shared. Modify only your own synthetic project "
    "resources. Project tags are not access control or proof of ownership. "
    "Keep demo Patient 11534 for demonstrations; use disposable Patients for testing."
)

patient_list = st.container()
st.divider()
st.subheader("Create Patient")

if st.button("Refresh Clinics"):
    st.session_state.pop("fhir_patient_clinics", None)
    st.session_state.pop("fhir_patient_clinics_error", None)
    st.session_state.pop("fhir_patient_create_clinic", None)

if (
    "fhir_patient_clinics" not in st.session_state
    and "fhir_patient_clinics_error" not in st.session_state
):
    try:
        st.session_state["fhir_patient_clinics"] = search_project_organizations()
    except (ValueError, RuntimeError) as error:
        st.session_state["fhir_patient_clinics_error"] = str(error)

clinic_error = st.session_state.get("fhir_patient_clinics_error")
if clinic_error:
    st.error(f"Could not load project Clinics: {clinic_error}")
    st.info("You can create a Patient without a Clinic, or refresh Clinics to retry.")

clinic_bundle = st.session_state.get("fhir_patient_clinics", {})
clinic_options = {
    entry["resource"]["id"]: entry["resource"].get("name") or "Unnamed Organization"
    for entry in clinic_bundle.get("entry", [])
    if entry.get("resource", {}).get("id")
}

with st.form("fhir_patient_create"):
    create_name = st.text_input("Full name")
    create_birth = st.date_input(
        "Date of birth", value=date(2000, 1, 1),
        min_value=date(1900, 1, 1), max_value=date.today(),
    )
    selected_clinic = st.selectbox(
        "Clinic (optional)",
        [None] + list(clinic_options),
        format_func=lambda clinic_id: (
            "Not assigned" if clinic_id is None
            else f"{clinic_options[clinic_id]} ({clinic_id})"
        ),
        key="fhir_patient_create_clinic",
        disabled=bool(clinic_error),
    )
    st.caption("Shows one page of project-tagged Organizations only.")
    create_submitted = st.form_submit_button("Create Patient")

if create_submitted:
    try:
        if selected_clinic is not None and selected_clinic not in clinic_options:
            raise ValueError("Select a Clinic from the loaded project Organizations.")
        created = create_patient(
            create_name, create_birth, organization_id=selected_clinic
        )
        invalidate_patient_list()
        st.success(f"Patient created. ID: {created['id']}")
    except (ValueError, RuntimeError) as error:
        st.error(str(error))

st.divider()
st.subheader("Update Patient")
update_id = st.text_input(
    "Exact FHIR Patient ID to update", key="fhir_patient_update_id",
    on_change=clear_update_preview,
)
update_preview = st.session_state.get("fhir_patient_update_preview")
if update_preview is not None and update_preview["id"] != update_id:
    clear_update_preview()

if st.button("Preview / Load Patient"):
    clear_update_preview()
    try:
        loaded = get_patient(update_id)
        st.session_state["fhir_patient_update_preview"] = loaded
        st.session_state["fhir_patient_update_name"] = patient_name(loaded)
        try:
            loaded_birth = date.fromisoformat(loaded.get("birthDate", ""))
            if not date(1900, 1, 1) <= loaded_birth <= date.today():
                loaded_birth = None
        except ValueError:
            loaded_birth = None
        st.session_state["fhir_patient_update_birth"] = loaded_birth
    except (ValueError, RuntimeError) as error:
        st.error(str(error))

update_preview = st.session_state.get("fhir_patient_update_preview")
if update_preview is not None and update_preview["id"] == update_id:
    show_patient(update_preview)
    with st.form("fhir_patient_update"):
        new_name = st.text_input("New full name", key="fhir_patient_update_name")
        new_birth = st.date_input(
            "New date of birth", min_value=date(1900, 1, 1),
            max_value=date.today(), key="fhir_patient_update_birth",
        )
        update_submitted = st.form_submit_button("Update Previewed Patient")
    if update_submitted:
        try:
            updated = update_patient(update_preview["id"], new_name, new_birth)
            st.session_state.pop("fhir_patient_update_preview", None)
            clear_delete_preview()
            invalidate_patient_list()
            st.success(f"Patient updated. ID: {updated['id']}")
            st.info("Load the Patient again before making another update.")
        except (ValueError, RuntimeError) as error:
            st.error(str(error))

st.divider()
st.subheader("Delete Patient")
delete_id = st.text_input(
    "Exact FHIR Patient ID to delete", key="fhir_patient_delete_id",
    on_change=clear_delete_preview,
)
delete_preview = st.session_state.get("fhir_patient_delete_preview")
if delete_preview is not None and delete_preview["id"] != delete_id:
    clear_delete_preview()

if st.button("Preview Patient for Deletion"):
    clear_delete_preview()
    try:
        st.session_state["fhir_patient_delete_preview"] = get_patient(delete_id)
    except (ValueError, RuntimeError) as error:
        st.error(str(error))

delete_preview = st.session_state.get("fhir_patient_delete_preview")
if delete_preview is not None and delete_preview["id"] == delete_id:
    show_patient(delete_preview)
    confirmed = st.checkbox(
        f"I confirm Patient {delete_preview['id']} is my own disposable synthetic "
        "resource and I want to delete it.",
        key="fhir_patient_delete_confirm",
    )
    if st.button("Delete Previewed Patient", disabled=not confirmed):
        if confirmed and delete_preview["id"] == delete_id:
            try:
                if delete_patient(delete_preview["id"]):
                    st.session_state.pop("fhir_patient_delete_preview", None)
                    st.session_state.pop("fhir_patient_update_preview", None)
                    invalidate_patient_list()
                    st.success(
                        f"Deletion accepted. Patient ID: {delete_preview['id']}"
                    )
            except (ValueError, RuntimeError) as error:
                st.error(str(error))

with patient_list:
    st.subheader("Patient List")
    st.caption("One page of up to 20 project-tagged Patients. Refresh to check server changes.")
    if st.button("Refresh Patient List"):
        invalidate_patient_list()
    if "fhir_patient_list" not in st.session_state:
        try:
            st.session_state["fhir_patient_list"] = search_patients()
        except (ValueError, RuntimeError) as error:
            st.error(str(error))
    bundle = st.session_state.get("fhir_patient_list")
    if bundle is not None:
        patients = [entry["resource"] for entry in bundle.get("entry", [])]
        if patients:
            st.dataframe(
                [
                    {
                        "FHIR ID": patient.get("id", ""),
                        "Full name": patient_name(patient),
                        "Birth date": patient.get("birthDate", "Not specified"),
                        "Active": str(patient.get("active", "Not specified")),
                        "Clinic": (
                            (patient.get("managingOrganization") or {}).get("reference")
                            or "Not assigned"
                        ),
                    }
                    for patient in patients
                ],
                use_container_width=True, hide_index=True,
            )
        else:
            st.info("No project-tagged Patients found.")
