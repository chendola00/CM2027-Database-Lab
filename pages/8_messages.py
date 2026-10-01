import streamlit as st

from db.doctor import get_all_doctors
from db.patient import get_all_patients
from db.message import send_message, get_conversation

# helper functions
def display_conversation(messages, doctor_name, patient_name):
    """Display text and image messages between a doctor and a patient."""

    for message in messages:

        if message["sender_type"] == "doctor":
            sender_name = f"Dr. {doctor_name}"
        else:
            sender_name = patient_name

        # display sender and text
        if message.get("text"):
            st.write(f"**{sender_name}:** {message['text']}")
        else:
            st.write(f"**{sender_name}:**")

        # display image if present
        if message.get("image"):
            st.image(
                bytes(message["image"]),
                caption=message.get("image_name")
            )


def message_form(
    form_key,
    sender_id,
    sender_type,
    receiver_id,
    receiver_type
):
    """Create a form for sending text and/or image messages."""

    with st.form(form_key):

        text = st.text_area("Message")

        uploaded_image = st.file_uploader(
            "Attach image",
            type=["png", "jpg", "jpeg"]
        )

        submitted = st.form_submit_button("Send")

        if submitted:

            if text.strip() or uploaded_image is not None:

                image_data = None
                image_name = None
                image_type = None

                if uploaded_image is not None:
                    image_data = uploaded_image.getvalue()
                    image_name = uploaded_image.name
                    image_type = uploaded_image.type

                send_message(
                    sender_id,
                    sender_type,
                    receiver_id,
                    receiver_type,
                    text.strip() if text.strip() else None,
                    image_data,
                    image_name,
                    image_type
                )

                st.rerun()


# page
st.title("Messages")

# load users from PostgreSQL
doctors = get_all_doctors()
patients = get_all_patients()


# login
role = st.selectbox(
    "Login as",
    ["Doctor", "Patient"]
)


# DOCTOR view
if role == "Doctor":

    doctor_options = {
        f"{doctor[1]} (ID: {doctor[0]})": doctor
        for doctor in doctors
    }

    selected_doctor_label = st.selectbox(
        "Select doctor",
        doctor_options.keys()
    )

    selected_doctor = doctor_options[selected_doctor_label]

    doctor_id = selected_doctor[0]
    doctor_name = selected_doctor[1]

    st.success(f"Logged in as Dr. {doctor_name}")

    # only show patients assigned to this doctor
    doctor_patients = [
        patient
        for patient in patients
        if patient[5] == doctor_id
    ]

    if doctor_patients:

        patient_options = {
            f"{patient[1]} (ID: {patient[0]})": patient
            for patient in doctor_patients
        }

        selected_patient_label = st.selectbox(
            "Chat with patient",
            patient_options.keys()
        )

        selected_patient = patient_options[selected_patient_label]

        patient_id = selected_patient[0]
        patient_name = selected_patient[1]

        # get conversation from MongoDB
        messages = get_conversation(
            doctor_id,
            "doctor",
            patient_id,
            "patient"
        )

        st.subheader(f"Conversation with {patient_name}")

        display_conversation(
            messages,
            doctor_name,
            patient_name
        )

        message_form(
            "doctor_message_form",
            doctor_id,
            "doctor",
            patient_id,
            "patient"
        )

    else:
        st.info("No patients are assigned to this doctor.")


# PATIENT view
else:

    patient_options = {
        f"{patient[1]} (ID: {patient[0]})": patient
        for patient in patients
    }

    selected_patient_label = st.selectbox(
        "Select patient",
        patient_options.keys()
    )

    selected_patient = patient_options[selected_patient_label]

    patient_id = selected_patient[0]
    patient_name = selected_patient[1]

    # doctor assigned to patient
    doctor_id = selected_patient[5]
    doctor_name = selected_patient[6]

    st.success(f"Logged in as {patient_name}")

    st.write(f"Your doctor: **Dr. {doctor_name}**")

    # get conversation from MongoDB
    messages = get_conversation(
        patient_id,
        "patient",
        doctor_id,
        "doctor"
    )

    st.subheader(f"Conversation with Dr. {doctor_name}")

    display_conversation(
        messages,
        doctor_name,
        patient_name
    )

    message_form(
        "patient_message_form",
        patient_id,
        "patient",
        doctor_id,
        "doctor"
    )