import streamlit as st

from db.observation import (
    get_all_observations,
    add_observation,
    update_observation,
    delete_observation,
)
from db.appointment import get_all_appointments


st.title("Observations")

appointments = get_all_appointments()

appointment_options = {
    appointment[0]: (
        f"{appointment[1]} "
        f"{appointment[2].strftime('%H:%M')} - "
        f"{appointment[4]} - "
        f"{appointment[6]}"
    )
    for appointment in appointments
}

# Read
observations = get_all_observations()

if observations:
    st.subheader("Observation List")

    for observation in observations:
        (
            observation_id,
            observation_text,
            created_at,
            appointment_id,
            appointment_date,
            appointment_time,
            patient_name,
            doctor_name,
        ) = observation

        with st.expander(
            f"{observation_id} - "
            f"{patient_name} - "
            f"{created_at.strftime('%Y-%m-%d %H:%M')}"
        ):

            st.write(f"**Patient:** {patient_name}")
            st.write(f"**Doctor:** {doctor_name}")
            st.write(
                f"**Appointment:** "
                f"{appointment_date} "
                f"{appointment_time.strftime('%H:%M')}"
            )
            st.write(
                f"**Created at:** "
                f"{created_at.strftime('%Y-%m-%d %H:%M')}"
            )

            new_text = st.text_area(
                "Observation / Doctor note",
                value=observation_text,
                height=150,
                key=f"text_{observation_id}",
            )

            if st.button(
                "Update",
                key=f"update_{observation_id}",
            ):
                if not new_text.strip():
                    st.warning(
                        "Observation text cannot be empty."
                    )
                else:
                    update_observation(
                        observation_id,
                        new_text,
                    )

                    st.success("Observation updated.")
                    st.rerun()

            if st.button(
                "Delete",
                key=f"delete_{observation_id}",
            ):
                try:
                    delete_observation(
                        observation_id
                    )

                    st.success("Observation deleted.")
                    st.rerun()

                except Exception:
                    st.error(
                        "This observation cannot be deleted because "
                        "other records are linked to it."
                    )

else:
    st.info("No observations found.")

# Create
st.divider()
st.subheader("Add New Observation")

if appointments:

    with st.form("add_observation_form"):

        selected_appointment = st.selectbox(
            "Appointment",
            list(appointment_options.keys()),
            format_func=lambda x: appointment_options[x],
        )

        observation_text = st.text_area(
            "Doctor note",
            height=180,
            placeholder=(
                "Enter free-text clinical notes here..."
            ),
        )

        submitted = st.form_submit_button(
            "Add Observation"
        )

        if submitted:

            if not observation_text.strip():
                st.warning(
                    "Please enter an observation."
                )

            else:
                add_observation(
                    observation_text,
                    selected_appointment,
                )

                st.success("Observation added.")
                st.rerun()

else:
    st.warning(
        "Please add an appointment before "
        "creating an observation."
    )