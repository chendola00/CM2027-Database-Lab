from datetime import date

import streamlit as st

from db.patient import (
    get_all_patients,
    add_patient,
    update_patient,
    delete_patient,
)
from db.clinic import get_all_clinics
from db.doctor import get_all_doctors


st.title("Patients")

clinics = get_all_clinics()
doctors = get_all_doctors()

clinic_options = {
    clinic[0]: clinic[1]
    for clinic in clinics
}

doctor_options = {
    doctor[0]: doctor[1]
    for doctor in doctors
}


# -------------------------
# Read
# -------------------------
patients = get_all_patients()

if patients:
    st.subheader("Patient List")

    for patient in patients:
        (
            patient_id,
            patient_name,
            date_of_birth,
            clinic_id,
            clinic_name,
            doctor_id,
            doctor_name,
        ) = patient

        with st.expander(f"{patient_id} - {patient_name}"):

            st.write(f"**Date of birth:** {date_of_birth}")
            st.write(f"**Clinic:** {clinic_name}")
            st.write(f"**Assigned doctor:** {doctor_name}")

            new_name = st.text_input(
                "Patient name",
                value=patient_name,
                key=f"name_{patient_id}",
            )

            new_dob = st.date_input(
                "Date of birth",
                value=date_of_birth,
                min_value=date(1900, 1, 1),
                max_value=date.today(),
                key=f"dob_{patient_id}",
            )

            clinic_ids = list(clinic_options.keys())

            selected_clinic = st.selectbox(
                "Clinic",
                clinic_ids,
                index=clinic_ids.index(clinic_id),
                format_func=lambda x: clinic_options[x],
                key=f"clinic_{patient_id}",
            )

            doctor_ids = list(doctor_options.keys())

            selected_doctor = st.selectbox(
                "Doctor",
                doctor_ids,
                index=doctor_ids.index(doctor_id),
                format_func=lambda x: doctor_options[x],
                key=f"doctor_{patient_id}",
            )

            if st.button(
                "Update",
                key=f"update_{patient_id}",
            ):
                update_patient(
                    patient_id,
                    new_name,
                    new_dob,
                    selected_clinic,
                    selected_doctor,
                )

                st.success("Patient updated.")
                st.rerun()

            if st.button(
                "Delete",
                key=f"delete_{patient_id}",
            ):
                try:
                    delete_patient(patient_id)

                    st.success("Patient deleted.")
                    st.rerun()

                except Exception:
                    st.error(
                        "This patient cannot be deleted because "
                        "other records are linked to it."
                    )

else:
    st.info("No patients found.")


# -------------------------
# Create
# -------------------------
st.divider()
st.subheader("Add New Patient")

if clinics and doctors:

    with st.form("add_patient_form"):

        patient_name = st.text_input("Patient name")

        date_of_birth = st.date_input(
            "Date of birth",
            min_value=date(1900, 1, 1),
            max_value=date.today(),
        )

        selected_clinic = st.selectbox(
            "Clinic",
            list(clinic_options.keys()),
            format_func=lambda x: clinic_options[x],
        )

        selected_doctor = st.selectbox(
            "Doctor",
            list(doctor_options.keys()),
            format_func=lambda x: doctor_options[x],
        )

        submitted = st.form_submit_button(
            "Add Patient"
        )

        if submitted:

            if not patient_name:
                st.warning(
                    "Please enter a patient name."
                )

            else:
                add_patient(
                    patient_name,
                    date_of_birth,
                    selected_clinic,
                    selected_doctor,
                )

                st.success("Patient added.")
                st.rerun()

else:
    st.warning(
        "Please add a clinic and a doctor "
        "before creating a patient."
    )