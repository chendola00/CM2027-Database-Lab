import streamlit as st

st.set_page_config(
    page_title="Healthcare Database",
    layout="wide"
)

def home():
    st.title("CM2027 Databases and Data Models")
    st.write("Author: Pei-Rong Chen")
    st.write("Select a legacy database page, FHIR R4 page, or DuckLake dashboard from the sidebar.")


page = st.navigation({
    "": [st.Page(home, title="Home", default=True)],
    "Lab 1 & 2 — Legacy Databases": [
        st.Page("pages/1_clinics.py", title="Clinics"),
        st.Page("pages/2_departments.py", title="Departments"),
        st.Page("pages/3_doctors.py", title="Doctors"),
        st.Page("pages/4_patients.py", title="Patients"),
        st.Page("pages/5_appointments.py", title="Appointments"),
        st.Page("pages/6_observations.py", title="Observations"),
        st.Page("pages/7_diagnoses.py", title="Diagnoses"),
        st.Page("pages/8_messages.py", title="Messages (MongoDB)"),
        st.Page("pages/9_graph_database.py", title="Graph Database (Neo4j)"),
    ],
    "Lab 3 — FHIR R4": [
        st.Page("pages/10_fhir_organizations.py", title="FHIR Organizations"),
        st.Page("pages/11_fhir_patients.py", title="FHIR Patients"),
        st.Page("pages/12_fhir_practitioners.py", title="FHIR Practitioners"),
        st.Page("pages/14_fhir_appointments.py", title="FHIR Appointments"),
        st.Page("pages/15_fhir_observations.py", title="FHIR Observations"),
        st.Page("pages/16_fhir_conditions.py", title="FHIR Conditions"),
        st.Page("pages/17_fhir_attachments.py", title="FHIR Attachments"),
    ],
    "Analytics": [
        st.Page("pages/13_ducklake.py", title="DuckLake Dashboard"),
    ],
})
page.run()
