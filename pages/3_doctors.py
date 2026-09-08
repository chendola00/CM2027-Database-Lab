import streamlit as st

from db.doctor import (
    get_all_doctors,
    add_doctor,
    update_doctor,
    delete_doctor,
)

from db.department import get_all_departments


st.title("Doctors")


# -------------------------
# Prepare department dropdown
# -------------------------
departments = get_all_departments()

department_options = {
    department[0]: department[1]
    for department in departments
}


# -------------------------
# Read
# -------------------------
doctors = get_all_doctors()

if doctors:
    st.subheader("Doctor List")

    for doctor in doctors:
        doctor_id, doctor_name, department_id = doctor

        with st.expander(f"{doctor_id} - {doctor_name}"):

            st.write(
                f"**Department:** "
                f"{department_options.get(department_id)}"
            )

            # -------------------------
            # Update
            # -------------------------
            st.markdown("### Edit Doctor")

            new_name = st.text_input(
                "Doctor name",
                value=doctor_name,
                key=f"name_{doctor_id}"
            )

            department_ids = list(department_options.keys())

            selected_department = st.selectbox(
                "Department",
                department_ids,
                index=department_ids.index(department_id),
                format_func=lambda x: department_options[x],
                key=f"department_{doctor_id}"
            )

            if st.button(
                "Update",
                key=f"update_{doctor_id}"
            ):
                update_doctor(
                    doctor_id,
                    new_name,
                    selected_department
                )

                st.success("Doctor updated.")
                st.rerun()

            # -------------------------
            # Delete
            # -------------------------
            if st.button(
                "Delete",
                key=f"delete_{doctor_id}"
            ):
                try:
                    delete_doctor(doctor_id)

                    st.success("Doctor deleted.")
                    st.rerun()

                except Exception:
                    st.error(
                        "This doctor cannot be deleted because "
                        "other records are linked to it."
                    )

else:
    st.info("No doctors found.")


# -------------------------
# Create
# -------------------------
st.divider()
st.subheader("Add New Doctor")

if departments:

    with st.form("add_doctor_form"):

        doctor_name = st.text_input("Doctor name")

        selected_department = st.selectbox(
            "Department",
            list(department_options.keys()),
            format_func=lambda x: department_options[x]
        )

        submitted = st.form_submit_button("Add Doctor")

        if submitted:

            if not doctor_name:
                st.warning("Please enter a doctor name.")

            else:
                add_doctor(
                    doctor_name,
                    selected_department
                )

                st.success("Doctor added.")
                st.rerun()

else:
    st.warning(
        "Please add a department before creating a doctor."
    )