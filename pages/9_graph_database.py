import streamlit as st

from db.neo4j_graph import (
    get_graph_statistics,
    get_graph_patients,
    get_patient_path
)


st.title("Graph Database")

st.write(
    "This page uses Neo4j to represent the healthcare database "
    "as nodes and relationships."
)


# database statistics
st.header("Database Statistics")

statistics = get_graph_statistics()

col1, col2, col3, col4 = st.columns(4)

col1.metric("Clinics", statistics.get("Clinic", 0))
col2.metric("Departments", statistics.get("Department", 0))
col3.metric("Doctors", statistics.get("Doctor", 0))
col4.metric("Patients", statistics.get("Patient", 0))

col5, col6, col7, col8 = st.columns(4)

col5.metric(
    "Appointments",
    statistics.get("Appointment", 0)
)

col6.metric(
    "Observations",
    statistics.get("Observation", 0)
)

col7.metric(
    "Diagnoses",
    statistics.get("Diagnosis", 0)
)

col8.metric(
    "Attachments",
    statistics.get("Attachment", 0)
)


# explore patient relationships
st.header("Explore Patient Relationships")

patients = get_graph_patients()

patient_options = {
    f"{patient['patient_name']} "
    f"(ID: {patient['patient_id']})": patient
    for patient in patients
}


if patients:

    selected_label = st.selectbox(
        "Select patient",
        patient_options.keys()
    )

    selected_patient = patient_options[selected_label]

    patient_id = selected_patient["patient_id"]

    records = get_patient_path(patient_id)


    if records:

        first_record = records[0]

        st.subheader("Healthcare Path")

        st.write(
            f"**Clinic:** {first_record['clinic']}"
        )

        st.write(
            f"**Department:** "
            f"{first_record['department']}"
        )

        st.write(
            f"**Doctor:** Dr. {first_record['doctor']}"
        )

        st.write(
            f"**Patient:** {first_record['patient']}"
        )


        st.subheader("Clinical Information")

        appointments = {}

        for record in records:

            appointment_id = record["appointment_id"]

            if appointment_id is None:
                continue

            if appointment_id not in appointments:
                appointments[appointment_id] = {
                    "date": record["appointment_date"],
                    "observations": []
                }

            if record["observation_id"] is not None:

                appointments[
                    appointment_id
                ]["observations"].append({
                    "observation_id":
                        record["observation_id"],

                    "observation":
                        record["observation"],

                    "diagnoses":
                        record["diagnoses"],

                    "attachments":
                        record["attachments"],
                })


        # display appointments
        for appointment_id, appointment in appointments.items():

            st.write(
                f"### Appointment {appointment_id} "
                f"— {appointment['date']}"
            )

            if not appointment["observations"]:
                st.info(
                    "No observations for this appointment."
                )

            for observation in appointment["observations"]:

                st.write(
                    f"**Observation "
                    f"{observation['observation_id']}:** "
                    f"{observation['observation']}"
                )

                if observation["diagnoses"]:

                    st.write("**Diagnoses:**")

                    for diagnosis in observation["diagnoses"]:
                        st.write(f"- {diagnosis}")


                if observation["attachments"]:

                    st.write("**Attachments:**")

                    for attachment in observation["attachments"]:

                        if attachment is not None:

                            st.write(
                                f"- "
                                f"{attachment['attachment_name']} "
                                f"({attachment['attachment_type']})"
                            )

                st.write("")

            st.divider()

    else:
        st.info(
            "No graph data found for this patient."
        )

else:
    st.info("No patients found.")