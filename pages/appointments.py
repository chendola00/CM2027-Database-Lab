from datetime import time

import streamlit as st

from db.appointment import (
    get_all_appointments,
    add_appointment,
    update_appointment,
    delete_appointment,
)
from db.patient import get_all_patients
from db.doctor import get_all_doctors


st.title("Appointments")

patients = get_all_patients()
doctors = get_all_doctors()

patient_options = {
    patient[0]: patient[1]
    for patient in patients
}

doctor_options = {
    doctor[0]: doctor[1]
    for doctor in doctors
}

# Read
appointments = get_all_appointments()

if appointments:
    st.subheader("Appointment List")

    for appointment in appointments:
        (
            appointment_id,
            appointment_date,
            appointment_time,
            patient_id,
            patient_name,
            doctor_id,
            doctor_name,
        ) = appointment

        with st.expander(
            f"{appointment_id} - "
            f"{appointment_date} "
            f"{appointment_time.strftime('%H:%M')}"
        ):
            st.write(f"**Patient:** {patient_name}")
            st.write(f"**Doctor:** {doctor_name}")

            new_date = st.date_input(
                "Appointment date",
                value=appointment_date,
                key=f"date_{appointment_id}",
            )

            new_time = st.time_input(
                "Appointment time",
                value=appointment_time,
                key=f"time_{appointment_id}",
            )

            patient_ids = list(patient_options.keys())

            selected_patient = st.selectbox(
                "Patient",
                patient_ids,
                index=patient_ids.index(patient_id),
                format_func=lambda x: patient_options[x],
                key=f"patient_{appointment_id}",
            )

            doctor_ids = list(doctor_options.keys())

            selected_doctor = st.selectbox(
                "Doctor",
                doctor_ids,
                index=doctor_ids.index(doctor_id),
                format_func=lambda x: doctor_options[x],
                key=f"doctor_{appointment_id}",
            )

            if st.button(
                "Update",
                key=f"update_{appointment_id}",
            ):
                update_appointment(
                    appointment_id,
                    new_date,
                    new_time,
                    selected_doctor,
                    selected_patient,
                )

                st.success("Appointment updated.")
                st.rerun()

            if st.button(
                "Delete",
                key=f"delete_{appointment_id}",
            ):
                try:
                    delete_appointment(appointment_id)

                    st.success("Appointment deleted.")
                    st.rerun()

                except Exception:
                    st.error(
                        "This appointment cannot be deleted because "
                        "other records are linked to it."
                    )

else:
    st.info("No appointments found.")

# Create
st.divider()
st.subheader("Add New Appointment")

if patients and doctors:

    with st.form("add_appointment_form"):

        appointment_date = st.date_input(
            "Appointment date"
        )

        appointment_time = st.time_input(
            "Appointment time",
            value=time(9, 0),
        )

        selected_patient = st.selectbox(
            "Patient",
            list(patient_options.keys()),
            format_func=lambda x: patient_options[x],
        )

        selected_doctor = st.selectbox(
            "Doctor",
            list(doctor_options.keys()),
            format_func=lambda x: doctor_options[x],
        )

        submitted = st.form_submit_button(
            "Add Appointment"
        )

        if submitted:
            add_appointment(
                appointment_date,
                appointment_time,
                selected_doctor,
                selected_patient,
            )

            st.success("Appointment added.")
            st.rerun()

else:
    st.warning(
        "Please add at least one patient and one doctor "
        "before creating an appointment."
    )