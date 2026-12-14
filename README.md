
# Healthcare Database Management System

**KTH Royal Institute of Technology — CM2027 Database Labs 1–3**

![Python](https://img.shields.io/badge/Python-3.11-3776AB?logo=python&logoColor=white)
![Streamlit](https://img.shields.io/badge/Streamlit-FF4B4B?logo=streamlit&logoColor=white)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-4169E1?logo=postgresql&logoColor=white)
![Neo4j](https://img.shields.io/badge/Neo4j-4581C3?logo=neo4j&logoColor=white)
![MongoDB](https://img.shields.io/badge/MongoDB-47A248?logo=mongodb&logoColor=white)
![FHIR](https://img.shields.io/badge/HL7_FHIR-R4-orange)
![DuckDB](https://img.shields.io/badge/DuckDB-FFF000?logo=duckdb&logoColor=black)
![DuckLake](https://img.shields.io/badge/DuckLake-Analytics-blue)

## Project Overview

A healthcare database management application developed as part of the CM2027 course at KTH Royal Institute of Technology.

The project explores healthcare data management, database design, interoperability, and analytics through a Python-based Streamlit application.

Across three laboratory assignments, the project progresses from relational database modeling to graph-based healthcare data management, document-oriented messaging, standardized FHIR resources, and local analytical storage.

The application is intended for educational purposes and uses synthetic healthcare data.

## Key Features

- Relational healthcare data modeling using PostgreSQL.
- Graph-based clinical data management and relationship exploration using Neo4j.
- Doctor–patient messaging with image attachments using MongoDB.
- Standardized healthcare resource management through HL7 FHIR R4.
- Local FHIR data synchronization and analytical reporting using DuckDB and DuckLake.
- Interactive multi-page application built with Python and Streamlit.
- Automated testing for FHIR validation, attachment integrity, and local data storage.

## Application Preview

### Application Overview

The Streamlit application provides a unified interface for healthcare database operations, FHIR resource management, and local analytics.

![Application Overview](docs/images/overview.png)

### Patient Management

Healthcare records can be created, retrieved, updated, and deleted through the application interface.

![Patient Management](docs/images/patient-management.png)

### Graph Database

Neo4j represents healthcare entities as nodes and relationships, allowing clinical pathways and patient-related information to be explored through graph queries.

![Neo4j Graph Visualization](docs/images/graph-database.png)

### FHIR Integration

The application interacts with a HAPI FHIR R4 server to manage standardized healthcare resources.

![FHIR Integration](docs/images/fhir-integration.png)

## Technology Stack

| Technology | Purpose |
|---|---|
| Python 3.11 | Application development and data processing |
| Streamlit 1.63.0 | Interactive web application |
| PostgreSQL / psycopg | Relational database modeling |
| Neo4j / Cypher | Graph-based healthcare data and relationships |
| MongoDB / PyMongo | Doctor–patient messaging |
| HL7 FHIR R4 | Healthcare data interoperability |
| HAPI FHIR | FHIR resource management |
| Requests | HTTP communication with the FHIR server |
| DuckDB 1.5.2 | Analytical queries |
| DuckLake | Local analytical storage |
| unittest | Automated testing |

## System Architecture

```mermaid
flowchart TD
    U["User / Web Browser"] --> A["Python + Streamlit"]

    A --> L["Legacy Database Pages"]
    A --> F["FHIR Resource Pages"]
    A --> R["Analytics Dashboard"]

    L --> N["Neo4j: Clinical Records and Relationships"]
    L --> M["MongoDB: Messaging and Image Attachments"]

    F --> H["HAPI FHIR R4 Server"]

    H -->|"Manual Read-only Sync"| D["DuckDB / DuckLake"]
    R -->|"Analytical Queries"| D

    subgraph Lab1["Original Lab 1 Implementation"]
        P["PostgreSQL"]
        S["Relational Schema and Seed Data"]
        P --- S
    end

    P -.->|"Replaced for Legacy CRUD in Lab 2"| N
```

The application consists of three main components:

- **Legacy database pages:** Healthcare records and relationships are managed through Neo4j, while messaging is handled by MongoDB.
- **FHIR resource pages:** Standardized healthcare resources are managed separately through the HAPI FHIR R4 server.
- **Analytics dashboard:** FHIR resources are synchronized into local DuckLake storage and queried using DuckDB.

The original PostgreSQL implementation is retained as part of Lab 1. It is no longer the backend for the current legacy CRUD pages.

## Project Development

### Lab 1 – Relational Database

Lab 1 models clinics, departments, doctors, patients, appointments, observations, diagnoses, and attachments in PostgreSQL.

The original schema, seed data, and connection module remain in:

- `database/schema.sql`
- `database/seed.sql`
- `db/connection.py`

The current legacy CRUD pages use Neo4j following Lab 2; they no longer use PostgreSQL.

### Lab 2 – Graph Database and Messaging

Neo4j stores healthcare records and their relationships. The application supports CRUD operations and graph exploration.

Legacy observation attachments are saved in `uploads/`, with metadata stored in Neo4j.

MongoDB stores doctor–patient messages, including image attachments.

The messaging page uses a simple identity selector rather than authenticated login.

### Lab 3 – FHIR and DuckLake

The FHIR pages use the KTH HAPI FHIR R4 server separately from the legacy databases.

The application supports the following FHIR resources:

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

FHIR resources use a project tag to distinguish the project's data on the shared server.

Clinical changes require a preview and confirmation.

Attachments support PDF, PNG, and JPEG files up to **1 MiB**. A document links to a Patient and Practitioner, and optionally to an Observation belonging to that Patient.

File content stays inline on the FHIR server. External attachment URLs are not fetched.

#### Local Analytics with DuckDB and DuckLake

The DuckLake Dashboard provides a local analytical mirror of all eight FHIR resource types.

Click **Sync FHIR to DuckLake** to refresh the local data manually. Synchronization reads from HAPI without modifying server data.

DuckDB runs analytical queries using DuckLake storage.

Available reports include:

- FHIR resource counts
- Appointment statuses
- Heart-rate measurements
- Diagnosis statuses
- Document types
- Resource relationships

DuckLake stores **document metadata only**, without attachment content.

Local mirror files are stored under `.local/ducklake/`.

## Repository Structure

```text
CM2027-Database-Lab/
├── database/          # Database schemas and seed data
├── db/                # Database connections and operations
├── docs/
│   └── images/        # Application screenshots
├── pages/             # Streamlit application pages
├── scripts/           # Utility and persistence scripts
├── tests/             # Automated tests
├── uploads/           # Local attachment storage
├── Menu.py            # Application entry point
├── requirements.txt   # Python dependencies
├── .env.example       # Environment configuration template
├── .gitignore
└── README.md
```

## Installation

### 1. Clone the repository

```bash
git clone https://github.com/chendola00/CM2027-Database-Lab.git
cd CM2027-Database-Lab
```

### 2. Set up the Python environment

Using Python 3.11:

```bash
python3.11 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

Reuse an existing virtual environment if one is already available.

### 3. Configure environment variables

Create a local `.env` file if one does not already exist:

```bash
test -f .env || cp .env.example .env
```

Edit `.env` with the appropriate database connection settings.

| Variables | Used for |
|---|---|
| `DB_NAME`, `DB_USER`, `DB_PASSWORD`, `DB_HOST`, `DB_PORT` | Original PostgreSQL connection |
| `NEO4J_URI`, `NEO4J_USER`, `NEO4J_PASSWORD` | Neo4j |
| `MONGO_URI`, `MONGO_DB_NAME` | MongoDB messaging |
| `FHIR_BASE_URL` | Optional FHIR server override |

`FHIR_BASE_URL` is not included in `.env.example`.

Without an override, the application uses the KTH HAPI FHIR server:

```text
https://hapi-fhir.app.cloud.cbh.kth.se/fhir/
```

The legacy pages require running Neo4j and MongoDB services. The FHIR pages require network access to the HAPI FHIR server.

A Neo4j seed file is available at `database/neo4j_seed.cypher` for a dedicated project database.

### 4. Initialize DuckLake

Before using DuckLake or running its tests, execute the local persistence check:

```bash
python -B scripts/ducklake_persistence_poc.py
```

This downloads the DuckLake extension on first use and creates a small local synthetic dataset without contacting HAPI.

## Running the Application

With the virtual environment activated:

```bash
python -m streamlit run Menu.py
```

Open the application in your browser:

```text
http://localhost:8501
```

The sidebar groups the legacy database pages, FHIR resource pages, and DuckLake Dashboard.

## Testing

Run the automated tests from the repository root:

```bash
.venv/bin/python -B -m unittest discover -s tests -v
```

The tests cover:

- FHIR resource validation
- Mocked user interface actions
- Attachment integrity
- FHIR data synchronization logic
- Isolated DuckLake storage

The tests do not make live HAPI requests.

DuckLake tests create temporary local catalogs.

## Limitations and Data Privacy

- This project is an educational prototype and is not intended for production clinical use.
- Use synthetic healthcare data and documents only.
- Project tags distinguish resources but do not provide access control.
- The messaging interface uses an identity selector rather than authenticated login.
- The legacy databases remain separate from FHIR. Existing messages and attachments are not automatically migrated.
- FHIR lists generally display one search page. DuckLake collects all pages, but reports require manual synchronization to remain current.
- Keep credentials, private uploads, and local database files out of Git.
- Use one writer at a time for the DuckLake mirror.

## Academic Context

- **Institution:** KTH Royal Institute of Technology
- **Course:** CM2027
- **Year:** 2026
- **Project Type:** Academic Healthcare Database Application
- **Focus Areas:** Database Systems, Health Informatics, Healthcare Interoperability, and Data Analytics

## Author

**Pei-Rong Chen**

MSc Student in Data-driven Health  
KTH Royal Institute of Technology, Stockholm, Sweden

[LinkedIn](https://www.linkedin.com/in/pei-rong-chen) | [GitHub](https://github.com/chendola00)
