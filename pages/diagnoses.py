import streamlit as st

from db.diagnosis import (
    get_all_diagnoses,
    add_diagnosis,
    update_diagnosis,
    delete_diagnosis,
)

from db.observation import get_all_observations


st.title("Diagnoses")


# -------------------------
# Prepare Observation dropdown
# -------------------------
observations = get_all_observations()

observation_options = {
    observation[0]: (
        f"{observation[6]} | "
        f"{observation[4]} | "
        f"{observation[1][:60]}"
    )
    for observation in observations
}


# -------------------------
# Read
# -------------------------
diagnoses = get_all_diagnoses()

if diagnoses:
    st.subheader("Diagnosis List")

    for diagnosis in diagnoses:
        (
            diagnosis_id,
            diagnosis_text,
            observation_id,
            observation_text,
            appointment_date,
            patient_name,
            doctor_name,
        ) = diagnosis

        with st.expander(
            f"{diagnosis_id} - {patient_name} - {diagnosis_text}"
        ):

            st.write(f"**Patient:** {patient_name}")
            st.write(f"**Doctor:** {doctor_name}")
            st.write(f"**Appointment:** {appointment_date}")
            st.write(f"**Observation:** {observation_text}")

            # -------------------------
            # Update
            # -------------------------
            st.markdown("### Edit Diagnosis")

            new_text = st.text_area(
                "Diagnosis",
                value=diagnosis_text,
                key=f"text_{diagnosis_id}",
            )

            observation_ids = list(
                observation_options.keys()
            )

            selected_observation = st.selectbox(
                "Observation",
                observation_ids,
                index=observation_ids.index(
                    observation_id
                ),
                format_func=lambda x: observation_options[x],
                key=f"observation_{diagnosis_id}",
            )

            if st.button(
                "Update",
                key=f"update_{diagnosis_id}",
            ):
                if not new_text.strip():
                    st.warning(
                        "Diagnosis text cannot be empty."
                    )
                else:
                    update_diagnosis(
                        diagnosis_id,
                        new_text,
                        selected_observation,
                    )

                    st.success("Diagnosis updated.")
                    st.rerun()

            # -------------------------
            # Delete
            # -------------------------
            if st.button(
                "Delete",
                key=f"delete_{diagnosis_id}",
            ):
                try:
                    delete_diagnosis(
                        diagnosis_id
                    )

                    st.success("Diagnosis deleted.")
                    st.rerun()

                except Exception:
                    st.error(
                        "This diagnosis cannot be deleted."
                    )

else:
    st.info("No diagnoses found.")


# -------------------------
# Create
# -------------------------
st.divider()
st.subheader("Add New Diagnosis")

if observations:

    with st.form("add_diagnosis_form"):

        selected_observation = st.selectbox(
            "Observation",
            list(observation_options.keys()),
            format_func=lambda x: observation_options[x],
        )

        diagnosis_text = st.text_area(
            "Diagnosis",
            placeholder="Enter diagnosis...",
        )

        submitted = st.form_submit_button(
            "Add Diagnosis"
        )

        if submitted:

            if not diagnosis_text.strip():
                st.warning(
                    "Please enter a diagnosis."
                )

            else:
                add_diagnosis(
                    diagnosis_text,
                    selected_observation,
                )

                st.success("Diagnosis added.")
                st.rerun()

else:
    st.warning(
        "Please add an observation before "
        "creating a diagnosis."
    )