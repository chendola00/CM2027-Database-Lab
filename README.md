# CM2027 Database Lab 2

Healthcare database application developed for CM2027 Databases and Data Models.

This project extends the application from Lab 1 by adding doctor-patient messaging with MongoDB. For the higher-grade part of Lab 2, the original relational database implementation has been replaced by Neo4j.

## Database Architecture

The application uses two active databases:

- **Neo4j** stores the healthcare data and relationships, including clinics, departments, doctors, patients, appointments, observations, diagnoses, and attachment metadata.
- **MongoDB** stores messages between doctors and patients. Messages can contain text, images, or both.

The original PostgreSQL schema and seed files from Lab 1 are retained for reference, but PostgreSQL is not used by the current Lab 2 application.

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

Uploaded observation files are stored in the local `uploads/` directory. Neo4j stores the attachment metadata, file path, and its relationship to the corresponding observation.

Message images are stored directly in MongoDB together with the message data.

## Features

- Manage clinics
- Manage departments
- Manage doctors
- Manage patients
- Manage appointments
- Manage observations
- Upload attachments to observations
- Manage diagnoses
- Send text messages between doctors and patients
- Send images between doctors and patients
- Explore healthcare relationships using Neo4j

## Project Structure

```text
Lab/
├── database/
│   ├── schema.sql
│   ├── seed.sql
│   └── neo4j_seed.cypher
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
│   └── message.py
├── pages/
│   ├── 1_clinics.py
│   ├── 2_departments.py
│   ├── 3_doctors.py
│   ├── 4_patients.py
│   ├── 5_appointments.py
│   ├── 6_observations.py
│   ├── 7_diagnoses.py
│   ├── 8_messages.py
│   └── 9_graph_database.py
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
git clone <repository-url>
cd CM2027-Database-Lab
```

### 2. Create a virtual environment

```bash
python3 -m venv .venv
source .venv/bin/activate
```

### 3. Install dependencies

```bash
pip install -r requirements.txt
```

### 4. Start MongoDB

Make sure that a MongoDB server is running locally on port `27017`.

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

Open Neo4j Browser and run:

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

The PostgreSQL variables are only needed for the retained Lab 1 implementation. The current Lab 2 application uses Neo4j and MongoDB.

### 7. Run the application

```bash
python -m streamlit run Menu.py
```

Then open:

```text
http://localhost:8501
```

## Lab 2 Database Design

In Lab 1, healthcare data was stored in PostgreSQL using tables, primary keys, foreign keys, and joins.

For the higher-grade implementation in Lab 2, this data is represented in Neo4j using nodes and relationships. For example, the relational connection between a doctor and a patient is represented as:

```text
(Doctor)-[:TREATS]->(Patient)
```

and clinical information can be traversed through:

```text
(Patient)-[:HAS_APPOINTMENT]->(Appointment)
         -[:HAS_OBSERVATION]->(Observation)
         -[:HAS_DIAGNOSIS]->(Diagnosis)
```

MongoDB is used separately for messaging because messages can naturally be represented as documents containing sender and receiver information, text, timestamps, and optional image data.