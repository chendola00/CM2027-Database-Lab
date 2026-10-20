# CM2027 Database Labs

Healthcare database application developed for the CM2027 Databases and Data Models course at KTH Royal Institute of Technology.

This project was developed across three database labs. It started as a relational healthcare database using PostgreSQL, was extended with Neo4j and MongoDB, and now includes FHIR resources and DuckLake storage.

The application is built with Python and Streamlit.

## Database Architecture

The project includes the following database technologies:

| Database | Purpose | Lab |
|---|---|---|
| PostgreSQL | Original relational healthcare database | Lab 1 |
| Neo4j | Healthcare entities and graph relationships | Lab 2 |
| MongoDB | Doctor-patient messaging | Lab 2 |
| HAPI FHIR Server | Healthcare data represented using FHIR resources | Lab 3 |
| DuckLake | Local analytical mirror of FHIR resources | Lab 3 |

The current application uses Neo4j and MongoDB for the original healthcare and messaging features. Lab 3 adds separate FHIR pages connected to the KTH HAPI FHIR Server and a local DuckLake reporting page.

The PostgreSQL schema and seed files from Lab 1 are retained for reference.

### Neo4j Graph Model

The main relationships are:

```text
Clinic
├── HAS_DEPARTMENT → Department
│                       └── HAS_DOCTOR → Doctor
│                                            └── TREATS → Patient
│
└── HAS_PATIENT → Patient

Doctor  ── HAS_APPOINTMENT ──→ Appointment
Patient ── HAS_APPOINTMENT ──→ Appointment

Appointment
└── HAS_OBSERVATION → Observation
                         ├── HAS_DIAGNOSIS → Diagnosis
                         └── HAS_ATTACHMENT → Attachment
```

Uploaded observation files are stored in the local `uploads/` directory. Neo4j stores their metadata, file paths, and relationships to observations.

Message images are stored directly in MongoDB together with the message data.

### FHIR Resource Model

Lab 3 uses the KTH HAPI FHIR Server, which supports FHIR R4.

The implementation currently includes four FHIR resource types:

- **Organization:** Represents a healthcare clinic.
- **Patient:** Represents a patient and can reference an Organization.
- **Practitioner:** Represents a healthcare professional.
- **PractitionerRole:** Connects a Practitioner to an Organization.

The main references are:

```text
Patient
    └── managingOrganization → Organization

Practitioner
    ↑
    │ practitioner
PractitionerRole
    │ organization
    ↓
Organization
```

FHIR resources are exchanged using JSON through the server's REST API.

Project-specific tags are used to identify the synthetic resources created for this lab on the shared FHIR server.

### DuckLake Architecture

DuckLake is used for local analytical storage of the FHIR resources.

The data flow is:

```text
KTH HAPI FHIR Server
        │
        │ GET requests
        ▼
FHIR Resource Collector
(db/fhir_mirror.py)
        │
        │ Validated complete collection
        ▼
DuckLake Storage
(db/ducklake_storage.py)
        │
        ├── Metadata catalog
        └── Managed Parquet data
        │
        ▼
Streamlit DuckLake Reports
(pages/13_ducklake.py)
```

The HAPI FHIR Server remains the operational source of truth. DuckLake stores a local analytical mirror and does not replace the server.

The DuckLake implementation supports:

- Collection of project-tagged FHIR resources
- Pagination across FHIR search results
- Full JSON preservation
- Transactional replacement of the local mirror
- Rollback when a refresh fails
- Persistent local storage
- Resource counts and synchronization metadata
- Patient–Organization and Practitioner–Organization relationship reports

The local DuckLake files are stored under `.local/ducklake/` and are excluded from Git.

## Features

### Lab 1 and Lab 2

- Manage clinics and departments
- Manage doctors and patients
- Manage appointments and observations
- Manage diagnoses
- Upload attachments to observations
- Send text and image messages between doctors and patients
- Explore healthcare relationships using Neo4j

### Lab 3

- Create, search, read, and update FHIR Organizations
- Create, search, read, and update FHIR Patients
- Create, search, read, and update FHIR Practitioners
- Create and search PractitionerRoles
- Link Patients to Organizations
- Link Practitioners to Organizations through PractitionerRoles
- Synchronize FHIR resources to DuckLake
- View resource counts and synchronization status
- View FHIR relationships using locally stored DuckLake data

## Project Structure

```text
Lab/
├── database/
│   ├── schema.sql
│   ├── seed.sql
│   └── neo4j_seed.cypher
│
├── db/
│   ├── connection.py
│   ├── neo4j_connection.py
│   ├── mongo_connection.py
│   ├── neo4j_graph.py
│   ├── clinic.py
│   ├── department.py
│   ├── doctor.py
│   ├── patient.py
│   ├── appointment.py
│   ├── observation.py
│   ├── diagnosis.py
│   ├── attachment.py
│   ├── message.py
│   ├── fhir_connection.py
│   ├── fhir_project.py
│   ├── fhir_organization.py
│   ├── fhir_patient.py
│   ├── fhir_practitioner.py
│   ├── fhir_practitioner_role.py
│   ├── fhir_mirror.py
│   └── ducklake_storage.py
│
├── pages/
│   ├── 1_clinics.py
│   ├── 2_departments.py
│   ├── 3_doctors.py
│   ├── 4_patients.py
│   ├── 5_appointments.py
│   ├── 6_observations.py
│   ├── 7_diagnoses.py
│   ├── 8_messages.py
│   ├── 9_graph_database.py
│   ├── 10_fhir_organizations.py
│   ├── 11_fhir_patients.py
│   ├── 12_fhir_practitioners.py
│   └── 13_ducklake.py
│
├── scripts/
│   ├── ducklake_persistence_poc.py
│   └── test_fhir_ducklake_integration.py
│
├── tests/
│   ├── test_fhir_mirror.py
│   ├── test_ducklake_storage.py
│   └── test_ducklake_page.py
│
├── uploads/
├── .env.example
├── .gitignore
├── Menu.py
├── requirements.txt
└── README.md
```

`schema.sql`, `seed.sql`, and `db/connection.py` belong to the original PostgreSQL implementation from Lab 1 and are retained for reference.

## Setup

### 1. Clone the repository

```bash
git clone https://github.com/chendola00/CM2027-Database-Lab.git
cd CM2027-Database-Lab
```

### 2. Create a virtual environment

Python 3.11 is recommended.

```bash
python3 -m venv .venv
source .venv/bin/activate
```

### 3. Install dependencies

```bash
pip install -r requirements.txt
```

### 4. Start MongoDB

Make sure a MongoDB server is running locally on port `27017`.

The application uses the database:

```text
healthcare_messages
```

The `messages` collection is created automatically when messages are added.

### 5. Start Neo4j

Start a local Neo4j database and make sure it is available at:

```text
neo4j://localhost:7687
```

Open Neo4j Browser and execute the statements in:

```text
database/neo4j_seed.cypher
```

This creates the constraints, initial nodes, and relationships used by the application.

### 6. Configure environment variables

Create a `.env` file based on `.env.example`:

```text
# PostgreSQL (Lab 1 reference)
DB_NAME=healthcare_lab
DB_USER=postgres
DB_PASSWORD=your_postgresql_password
DB_HOST=localhost
DB_PORT=5432

# Neo4j
NEO4J_URI=neo4j://localhost:7687
NEO4J_USER=neo4j
NEO4J_PASSWORD=your_neo4j_password

# MongoDB
MONGO_URI=mongodb://localhost:27017/
MONGO_DB_NAME=healthcare_messages
```

The PostgreSQL variables are only required for the original Lab 1 implementation.

The Lab 3 FHIR pages use the configured KTH HAPI FHIR Server:

```text
https://hapi-fhir.app.cloud.cbh.kth.se/fhir/
```

An internet connection is required for live FHIR operations.

### 7. Configure DuckLake

DuckLake uses DuckDB and the DuckLake extension for local analytical storage.

Before using DuckLake Reports, initialize the extension by running:

```bash
python scripts/ducklake_persistence_poc.py
```

This script installs the DuckLake extension into the project's local extension cache and verifies that DuckLake can persist data.

The application uses the local extension cache at:

```text
.local/ducklake_poc/extensions/
```

The default DuckLake storage is created automatically at:

```text
.local/ducklake/
```

Both directories are excluded from Git.

The application does not automatically download the DuckLake extension during synchronization.

### 8. Run the application

```bash
python -m streamlit run Menu.py
```

Open:

```text
http://localhost:8501
```

The Streamlit sidebar contains the original healthcare pages, FHIR resource management pages, and DuckLake Reports.

## Lab 3 Usage

### FHIR Resource Management

Use the following Streamlit pages:

- **FHIR Organizations:** Manage healthcare Organizations.
- **FHIR Patients:** Manage Patients and their Organization references.
- **FHIR Practitioners:** Manage Practitioners and PractitionerRoles.

The application uses synthetic project-tagged resources for Lab 3 testing.

### DuckLake Reports

Open **DuckLake Reports** from the sidebar.

1. Click **Sync FHIR to DuckLake**.
2. Wait for the collection and local refresh to complete.
3. Check the last successful synchronization time.
4. Review the resource counts and resource overview.
5. Explore Patient–Organization and Practitioner–Organization relationships.

Synchronization is manual. Opening the reporting page does not automatically request data from the FHIR server.

A successful refresh replaces the local mirror within a transaction. If validation or a database operation fails before commit, the previous committed mirror is preserved.

## Testing

The project includes automated tests for FHIR collection, DuckLake storage, and the Streamlit reporting page.

Run the tests with:

```bash
python -m unittest discover -s tests -v
```

The tests cover:

- FHIR pagination and project-tag validation
- Rejection of invalid or unsafe pagination links
- DuckLake persistence and full JSON preservation
- Transaction rollback after a simulated database failure
- Repeated refreshes and resource removal
- Streamlit reporting and manual synchronization behavior

A separate end-to-end integration script is also available:

```bash
python -B scripts/test_fhir_ducklake_integration.py
```

This script performs GET-only requests to the configured FHIR server and verifies persistence in an isolated local DuckLake test directory. It does not overwrite the default DuckLake mirror.

## Database Design Summary

### Lab 1: PostgreSQL

The original healthcare application used relational tables, primary keys, foreign keys, and SQL joins.

### Lab 2: Neo4j and MongoDB

Neo4j represents healthcare entities as nodes and their relationships as edges.

For example:

```text
(Doctor)-[:TREATS]->(Patient)
```

MongoDB stores doctor-patient messages as documents containing sender and receiver information, text, timestamps, and optional image data.

### Lab 3: FHIR and DuckLake

FHIR represents healthcare information as standardized resources connected through references.

For example:

```text
Patient.managingOrganization → Organization
```

and:

```text
PractitionerRole.practitioner → Practitioner
PractitionerRole.organization → Organization
```

DuckLake provides a separate analytical storage layer for the collected FHIR resources. It uses a metadata catalog and managed Parquet files, while the HAPI FHIR Server remains responsible for operational FHIR data.

This separation allows the application to manage healthcare resources through FHIR and analyze synchronized data locally using DuckLake.