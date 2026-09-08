from pathlib import Path
import uuid
import streamlit as st

from db.observation import (
    get_all_observations,
    add_observation,
    update_observation,
    delete_observation,
)
from db.appointment import get_all_appointments
from db.attachment import (
    get_attachments_by_observation,
    add_attachment,
    delete_attachment,
)

UPLOAD_DIR = Path("uploads")
UPLOAD_DIR.mkdir(exist_ok=True)

st.title("Observations")

# Appointments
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

            st.write(
                f"**Patient:** {patient_name}"
            )

            st.write(
                f"**Doctor:** {doctor_name}"
            )

            st.write(
                f"**Appointment:** "
                f"{appointment_date} "
                f"{appointment_time.strftime('%H:%M')}"
            )

            st.write(
                f"**Created at:** "
                f"{created_at.strftime('%Y-%m-%d %H:%M')}"
            )

            # Observation text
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

                    st.success(
                        "Observation updated."
                    )

                    st.rerun()


            if st.button(
                "Delete",
                key=f"delete_{observation_id}",
            ):

                try:

                    delete_observation(
                        observation_id
                    )

                    st.success(
                        "Observation deleted."
                    )

                    st.rerun()

                except Exception:

                    st.error(
                        "This observation cannot be deleted because "
                        "other records are linked to it."
                    )

            # Attachments
            st.divider()

            st.markdown(
                "#### Attachments"
            )

            attachments = (
                get_attachments_by_observation(
                    observation_id
                )
            )

            if attachments:

                for attachment in attachments:

                    (
                        attachment_id,
                        attachment_name,
                        attachment_path,
                        attachment_type,
                        _,
                    ) = attachment


                    file_path = Path(
                        attachment_path
                    )


                    st.write(
                        f"**{attachment_name}**"
                    )

                    if file_path.exists():

                        # Image preview
                        if (
                            attachment_type
                            and
                            attachment_type.startswith(
                                "image/"
                            )
                        ):

                            st.image(
                                str(file_path),
                                caption=attachment_name,
                                width=500,
                            )

                        # Download
                        with open(
                            file_path,
                            "rb"
                        ) as file:

                            st.download_button(
                                label=(
                                    f"Download "
                                    f"{attachment_name}"
                                ),
                                data=file.read(),
                                file_name=(
                                    attachment_name
                                ),
                                mime=(
                                    attachment_type
                                ),
                                key=(
                                    f"download_"
                                    f"{attachment_id}"
                                ),
                            )


                    else:

                        st.warning(
                            "The file is registered "
                            "in the database but is "
                            "not available locally."
                        )

                    # Delete attachment
                    if st.button(
                        "Delete attachment",
                        key=(
                            f"delete_attachment_"
                            f"{attachment_id}"
                        ),
                    ):

                        try:

                            if file_path.exists():
                                file_path.unlink()

                            delete_attachment(
                                attachment_id
                            )

                            st.success(
                                "Attachment deleted."
                            )

                            st.rerun()

                        except Exception:

                            st.error(
                                "The attachment "
                                "could not be deleted."
                            )


                    st.markdown("---")


            else:

                st.info(
                    "No attachments for "
                    "this observation."
                )

            # Add attachment later
            uploaded_file = st.file_uploader(
                "Upload file or image",
                key=f"upload_{observation_id}",
            )


            if uploaded_file is not None:

                if st.button(
                    "Add attachment",
                    key=(
                        f"add_attachment_"
                        f"{observation_id}"
                    ),
                ):

                    unique_name = (
                        f"{uuid.uuid4().hex}_"
                        f"{uploaded_file.name}"
                    )

                    save_path = (
                        UPLOAD_DIR /
                        unique_name
                    )


                    with open(
                        save_path,
                        "wb"
                    ) as file:

                        file.write(
                            uploaded_file.getbuffer()
                        )


                    add_attachment(
                        uploaded_file.name,
                        str(save_path),
                        uploaded_file.type,
                        observation_id,
                    )


                    st.success(
                        "Attachment uploaded."
                    )

                    st.rerun()

else:

    st.info(
        "No observations found."
    )

# Create
st.divider()

st.subheader(
    "Add New Observation"
)


if appointments:

    with st.form(
        "add_observation_form"
    ):

        # Appointment
        selected_appointment = (
            st.selectbox(
                "Appointment",
                list(
                    appointment_options.keys()
                ),
                format_func=(
                    lambda x:
                    appointment_options[x]
                ),
            )
        )

        # Doctor note
        observation_text = (
            st.text_area(
                "Doctor note",
                height=180,
                placeholder=(
                    "Enter free-text "
                    "clinical notes here..."
                ),
            )
        )

        # Attachments
        uploaded_files = (
            st.file_uploader(
                "Attach files or images (optional)",
                accept_multiple_files=True,
            )
        )

        # Submit
        submitted = (
            st.form_submit_button(
                "Add Observation"
            )
        )

        if submitted:

            if not observation_text.strip():

                st.warning(
                    "Please enter an observation."
                )

            else:
                # Create observation
                new_observation_id = (
                    add_observation(
                        observation_text,
                        selected_appointment,
                    )
                )

                # Save attachments
                for uploaded_file in uploaded_files:

                    unique_name = (
                        f"{uuid.uuid4().hex}_"
                        f"{uploaded_file.name}"
                    )

                    save_path = (
                        UPLOAD_DIR /
                        unique_name
                    )

                    with open(
                        save_path,
                        "wb"
                    ) as file:

                        file.write(
                            uploaded_file.getbuffer()
                        )

                    add_attachment(
                        uploaded_file.name,
                        str(save_path),
                        uploaded_file.type,
                        new_observation_id,
                    )

                st.success(
                    "Observation added."
                )

                st.rerun()

else:
    st.warning(
        "Please add an appointment "
        "before creating an observation."
    )