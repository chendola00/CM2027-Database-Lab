import streamlit as st

from db.clinic import (
    get_all_clinics,
    add_clinic,
    update_clinic,
    delete_clinic,
)


st.title("Clinics")

# -------------------------
# Read
# -------------------------
clinics = get_all_clinics()

if clinics:
    st.subheader("Clinic List")

    for clinic in clinics:
        clinic_id, clinic_name, address = clinic

        with st.expander(f"{clinic_id} - {clinic_name}"):
            st.write(f"**Address:** {address}")

            # -------------------------
            # Update
            # -------------------------
            st.markdown("### Edit Clinic")

            new_name = st.text_input(
                "Clinic name",
                value=clinic_name,
                key=f"name_{clinic_id}"
            )

            new_address = st.text_input(
                "Address",
                value=address,
                key=f"address_{clinic_id}"
            )

            if st.button(
                "Update",
                key=f"update_{clinic_id}"
            ):
                update_clinic(
                    clinic_id,
                    new_name,
                    new_address
                )

                st.success("Clinic updated.")
                st.rerun()

            # -------------------------
            # Delete
            # -------------------------
            if st.button(
                "Delete",
                key=f"delete_{clinic_id}"
            ):
                try:
                    delete_clinic(clinic_id)

                    st.success("Clinic deleted.")
                    st.rerun()

                except Exception:
                    st.error(
                        "This clinic cannot be deleted because "
                        "other records are linked to it."
                    )

else:
    st.info("No clinics found.")


# -------------------------
# Create
# -------------------------
st.divider()
st.subheader("Add New Clinic")

with st.form("add_clinic_form"):
    clinic_name = st.text_input("Clinic name")
    address = st.text_input("Address")

    submitted = st.form_submit_button("Add Clinic")

    if submitted:
        if not clinic_name or not address:
            st.warning("Please enter both clinic name and address.")
        else:
            add_clinic(clinic_name, address)

            st.success("Clinic added.")
            st.rerun()