import streamlit as st

from db.department import (
    get_all_departments,
    add_department,
    update_department,
    delete_department,
)

from db.clinic import get_all_clinics


st.title("Departments")


# Get clinics for dropdowns
clinics = get_all_clinics()

clinic_options = {
    clinic[0]: clinic[1]
    for clinic in clinics
}


# -------------------------
# Read
# -------------------------
departments = get_all_departments()

if departments:
    st.subheader("Department List")

    for department in departments:
        department_id, department_name, clinic_id = department

        with st.expander(
            f"{department_id} - {department_name}"
        ):

            st.write(
                f"**Clinic:** {clinic_options.get(clinic_id)}"
            )

            # -------------------------
            # Update
            # -------------------------
            st.markdown("### Edit Department")

            new_name = st.text_input(
                "Department name",
                value=department_name,
                key=f"name_{department_id}"
            )

            clinic_ids = list(clinic_options.keys())

            selected_clinic = st.selectbox(
                "Clinic",
                clinic_ids,
                index=clinic_ids.index(clinic_id),
                format_func=lambda x: clinic_options[x],
                key=f"clinic_{department_id}"
            )

            if st.button(
                "Update",
                key=f"update_{department_id}"
            ):
                update_department(
                    department_id,
                    new_name,
                    selected_clinic
                )

                st.success("Department updated.")
                st.rerun()

            # -------------------------
            # Delete
            # -------------------------
            if st.button(
                "Delete",
                key=f"delete_{department_id}"
            ):
                try:
                    delete_department(department_id)

                    st.success("Department deleted.")
                    st.rerun()

                except Exception:
                    st.error(
                        "This department cannot be deleted because "
                        "other records are linked to it."
                    )

else:
    st.info("No departments found.")


# -------------------------
# Create
# -------------------------
st.divider()
st.subheader("Add New Department")

if clinics:

    with st.form("add_department_form"):

        department_name = st.text_input(
            "Department name"
        )

        selected_clinic = st.selectbox(
            "Clinic",
            list(clinic_options.keys()),
            format_func=lambda x: clinic_options[x]
        )

        submitted = st.form_submit_button(
            "Add Department"
        )

        if submitted:

            if not department_name:
                st.warning(
                    "Please enter a department name."
                )

            else:
                add_department(
                    department_name,
                    selected_clinic
                )

                st.success("Department added.")
                st.rerun()

else:
    st.warning(
        "Please add a clinic before creating a department."
    )