# CM2027 Database Labs 1–3

## Project Overview

A healthcare database project for the CM2027 course at KTH, built with Python and Streamlit. The three labs explore relational databases, graph data, messaging, FHIR resources, and local analytics through one application.

## Technologies

- Python 3.11 and Streamlit 1.63.0
- PostgreSQL with psycopg
- Neo4j for healthcare data and relationships
- MongoDB with PyMongo for messaging
- KTH HAPI FHIR R4 server, accessed with requests
- DuckDB 1.5.2 with the DuckLake extension for local analytics

## Lab 1 – Relational Database

Lab 1 models clinics, departments, doctors, patients, appointments, observations, diagnoses, and attachments in PostgreSQL. The original schema, seed data, and connection module remain in `database/schema.sql`, `database/seed.sql`, and `db/connection.py`.

The current legacy CRUD pages use Neo4j following Lab 2; they no longer use PostgreSQL.

## Lab 2 – Graph Database and Messaging

Neo4j stores the healthcare records and their relationships. The application supports CRUD operations and graph exploration. Legacy observation attachments are saved in `uploads/`, with metadata in Neo4j.

MongoDB stores doctor–patient messages, including image attachments. The messaging page uses a simple identity selector rather than authenticated login.

## Lab 3 – FHIR and DuckLake

The FHIR pages use the KTH HAPI FHIR R4 server separately from the legacy databases. They support:

| Resource | Features |
|---|---|
| Organization | Create, read, search, update, and delete |
| Patient | Create, read, search, update, and delete; optional clinic reference |
| Practitioner | Create, read, search, and name updates |
| PractitionerRole | Create and view Practitioner–Organization affiliations |
| Appointment | Create, read, search, and reschedule booked appointments |
| Observation | Record and correct heart-rate measurements |
| Condition | Record confirmed ICD-10 I10 diagnoses and mark active diagnoses as resolved |
| DocumentReference | Upload, list, and download synthetic attachments |

FHIR resources use a project tag to distinguish the project's data on the shared server. Clinical changes require a preview and confirmation.

Attachments support PDF, PNG, and JPEG files up to **1 MiB**. A document links to a Patient and Practitioner, and optionally to an Observation belonging to that Patient. File content stays inline on the FHIR server. External attachment URLs are not fetched.

The DuckLake Dashboard provides a local analytical mirror of all eight resource types. Click **Sync FHIR to DuckLake** to refresh it manually. Synchronization reads from HAPI without changing server data. DuckDB runs analytical queries using DuckLake storage.

Reports include resource counts, appointment statuses, heart-rate values, diagnosis statuses, document types, and resource relationships. DuckLake stores **document metadata only**, without attachment content. Local mirror files are kept under `.local/ducklake/`.

## Installation

From the repository root, using Python 3.11:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
cp .env.example .env
```

Reuse an existing `.venv` or `.env` instead of overwriting it. Edit `.env` with your database settings:

| Variables | Used for |
|---|---|
| `DB_NAME`, `DB_USER`, `DB_PASSWORD`, `DB_HOST`, `DB_PORT` | Original PostgreSQL connection |
| `NEO4J_URI`, `NEO4J_USER`, `NEO4J_PASSWORD` | Neo4j |
| `MONGO_URI`, `MONGO_DB_NAME` | MongoDB messaging |
| `FHIR_BASE_URL` | Optional FHIR server override |

`FHIR_BASE_URL` is not included in `.env.example`. Without an override, the application uses `https://hapi-fhir.app.cloud.cbh.kth.se/fhir/`.

The legacy pages need running Neo4j and MongoDB services. FHIR pages need network access to HAPI. A Neo4j seed file is available at `database/neo4j_seed.cypher` for a dedicated project database.

Before using DuckLake or running its tests, run the local persistence check:

```bash
python -B scripts/ducklake_persistence_poc.py
```

This downloads the DuckLake extension on first use and creates a small local synthetic dataset without contacting HAPI.

## Running the Application

With the virtual environment activated:

```bash
python -m streamlit run Menu.py
```

Open `http://localhost:8501`. The sidebar groups the legacy database pages, FHIR pages, and DuckLake Dashboard.

## Testing

Run the automated tests from the repository root:

```bash
.venv/bin/python -B -m unittest discover -s tests -v
```

Tests cover FHIR validation, mocked UI actions, attachment integrity, and isolated DuckLake storage. They do not make live HAPI requests. DuckLake tests create temporary local catalogs.

## Notes

- Use synthetic data and documents only. Project tags are not access control; only change this project's resources.
- The legacy databases remain separate from FHIR; existing messages and attachments are not automatically migrated.
- FHIR lists generally show one search page. DuckLake collects all pages, but reports need a manual sync to stay current.
- Keep credentials, uploads, and local database files out of Git. Use one writer at a time for the DuckLake mirror.
