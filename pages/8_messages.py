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

        if message.get("text"):
            st.write(f"**{sender_name}:** {message['text']}")
        else:
            st.write(f"**{sender_name}:**")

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

                    if len(image_data) > 5 * 1024 * 1024:
                        st.error("Image size must be 5 MB or smaller.")
                        return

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
            else:
                st.warning("Please enter a message or attach an image.")


def logout():
    """Clear the current logged-in user."""
    st.session_state.logged_in = False
    st.session_state.user_id = None
    st.session_state.user_type = None
    st.session_state.user_name = None


# page
st.title("Messages")

# load users from Neo4j
doctors = get_all_doctors()
patients = get_all_patients()


# initialize login session
if "logged_in" not in st.session_state:
    st.session_state.logged_in = False

if "user_id" not in st.session_state:
    st.session_state.user_id = None

if "user_type" not in st.session_state:
    st.session_state.user_type = None

if "user_name" not in st.session_state:
    st.session_state.user_name = None


# LOGIN VIEW
if not st.session_state.logged_in:

    st.subheader("Login")

    role = st.selectbox(
        "Login as",
        ["Doctor", "Patient"]
    )

    if role == "Doctor":
        user_options = {
            f"Dr. {doctor[1]} (ID: {doctor[0]})": doctor
            for doctor in doctors
        }
    else:
        user_options = {
            f"{patient[1]} (ID: {patient[0]})": patient
            for patient in patients
        }

    selected_user_label = st.selectbox(
        "Select user",
        user_options.keys()
    )

    if st.button("Login"):
        selected_user = user_options[selected_user_label]

        st.session_state.logged_in = True
        st.session_state.user_id = selected_user[0]
        st.session_state.user_name = selected_user[1]
        st.session_state.user_type = role.lower()

        st.rerun()


# LOGGED-IN VIEW
else:

    user_id = st.session_state.user_id
    user_name = st.session_state.user_name
    user_type = st.session_state.user_type

    if user_type == "doctor":
        st.success(f"Logged in as Dr. {user_name}")
    else:
        st.success(f"Logged in as {user_name}")

    if st.button("Logout"):
        logout()
        st.rerun()


    # DOCTOR VIEW
    if user_type == "doctor":

        doctor_id = user_id
        doctor_name = user_name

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


    # PATIENT VIEW
    else:

        patient_id = user_id
        patient_name = user_name

        # find the logged-in patient's data
        selected_patient = next(
            patient
            for patient in patients
            if patient[0] == patient_id
        )

        doctor_id = selected_patient[5]
        doctor_name = selected_patient[6]

        st.write(f"Your doctor: **Dr. {doctor_name}**")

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