# CM2027 Database Labs 1–3

Healthcare database application for KTH Royal Institute of Technology, built with Python and Streamlit. The project demonstrates relational, graph, document, FHIR REST, and lakehouse storage models. Final demonstration: **October 23, 2026**.

## Lab progression and architecture

| Layer | Implementation | Current role |
|---|---|---|
| Lab 1 | PostgreSQL, psycopg | Original healthcare schema, seeds, and connection code retained |
| Lab 2 | Neo4j | Current legacy healthcare CRUD and relationship exploration |
| Lab 2 | MongoDB, PyMongo | Doctor–patient text/image messaging |
| Lab 3 | KTH HAPI FHIR R4 4.0.1, requests | Separate operational FHIR resource pages |
| Lab 3 analytics | DuckDB with the actual DuckLake extension | Persistent local analytical mirror of project FHIR data |

This is **not a complete migration** of Labs 1–2 to FHIR. The legacy pages still use Neo4j and MongoDB; current CRUD modules do not use PostgreSQL. The Lab 1 files `database/schema.sql`, `database/seed.sql`, and `db/connection.py` remain for reference.

```text
Streamlit Menu.py
├── Legacy pages → Neo4j healthcare data + MongoDB messages
├── FHIR pages → requests → KTH HAPI FHIR R4
└── DuckLake Dashboard
    └── explicit sync → project-scoped HAPI GET collection
        → validation/projection → local DuckLake transaction
        → metadata catalog + managed Parquet → local reports
```

HAPI remains the operational FHIR server. DuckLake is a manually refreshed analytical copy, with no write-back to HAPI. DuckDB is the query engine; DuckLake supplies the catalog/data format and managed storage. An ordinary DuckDB table or standalone Parquet export is not used as a substitute.

## Application navigation

Run `Menu.py` to open grouped navigation. Home does not open database pages automatically; only the selected page executes.

- **Lab 1 & 2 — Legacy Databases:** Clinics, Departments, Doctors, Patients, Appointments, Observations, Diagnoses, Messages (MongoDB), Graph Database (Neo4j).
- **Lab 3 — FHIR R4:** FHIR Organizations, Patients, Practitioners, Appointments, Observations, Conditions, Attachments.
- **Analytics:** DuckLake Dashboard.

Legacy healthcare relationships connect clinics, departments, doctors, patients, appointments, observations, diagnoses, and attachments. Observation uploads are stored in `uploads/` with metadata in Neo4j. MongoDB stores messages and their image bytes. Messaging identity selection is a demonstration UI, not authenticated login.

## FHIR implementation

| Resource | Supported backend operations and scope |
|---|---|
| Organization | Create/read/search/update/delete; project-scoped read/search helpers also available |
| Patient | Project-scoped create/read/search/update/delete; optional verified Organization reference |
| Practitioner | Project-scoped create/read/search/name update |
| PractitionerRole | Project-scoped create/read/search; Practitioner–Organization affiliation |
| Appointment | Project-scoped create/read/search; version-protected rescheduling of booked appointments |
| Observation | Project-scoped create/read/search; correction of scalar heart-rate measurements to `amended` |
| Condition | Project-scoped create/read/search; confirmed ICD-10 I10, with explicit `active → resolved` update |
| DocumentReference | Project-scoped create/read/search and validated inline download; no update/delete |

The UI exposes these operations through pages 10–12 and 14–17. PractitionerRole creation is on the Practitioners page. Appointment, Observation, and Condition writes require preview and separate confirmation. Resource IDs and versions protect update previews; conflicting updates require reload.

Main references:

- `Patient.managingOrganization → Organization`
- `PractitionerRole.practitioner → Practitioner`, `organization → Organization`
- `Appointment.participant.actor → Patient / Practitioner`
- `Observation.subject → Patient`, `performer → Practitioner`
- `Condition.subject → Patient`, `recorder → Practitioner`
- `DocumentReference.subject → Patient`, `author → Practitioner`, optional `context.related → Observation`

No direct Observation/Condition-to-Appointment field is invented. Encounter-based visit linkage is outside the current scope. A heart-rate measurement does not establish a hypertension diagnosis.

### Synthetic data and safe writes

`db/fhir_project.py` defines the stable project code and tag system `urn:kth:cm2027:lab3:synthetic-project`. Scoped searches use `_tag=system|code`; resources are checked locally for the exact pair. Referenced resources are verified before writes. Do not replace the configured project code when accessing this project's existing data.

**Use fictional data only. Tags are not authorization or proof of ownership.** The original Organization read/search/update/delete interfaces remain available for compatibility and are not all project-restricted; operate only on resources you own.

Appointment, Observation, Condition, and DocumentReference creation uses stable synthetic identifiers and conditional POST. Writes are never automatically retried. Retain both the identifier and original request details after an uncertain result. The newer UIs block uncertain creation attempts pending GET-only verification; their pending context lasts only for the Streamlit session.

### Attachments

The FHIR Attachments page accepts synthetic **PDF, PNG, and JPEG**, with a **1 MiB original-file limit**. It checks MIME/signature agreement, filename safety, strict Base64, and declared size. An optional Observation must belong to the selected Patient. Uploads retain their bytes, timestamp, and identifier through confirmation.

Document bytes remain inline in `DocumentReference.content.attachment.data` **on HAPI**. Explicit load/download retrieves and validates them; external URLs are not fetched. Signature checks are not malware scanning or complete PDF/image parsing. Existing legacy uploads are not automatically migrated.

## DuckLake collection, storage, and analytics

`db/fhir_mirror.py` collects all eight resource types with GET requests only. It follows validated pagination, rejects foreign tags and conflicting duplicates, and returns no partial collection on failure. HAPI opaque cursors require trusting the configured server to preserve search context; every returned resource is still checked locally.

`db/ducklake_storage.py` validates the complete collection before replacement. Resource rows and successful-sync metadata are committed in one transaction; pre-commit failures roll back to the previous committed mirror. Repeated refreshes replace logical records instead of accumulating duplicates.

- `fhir_resources`: seven full FHIR resource types plus explicitly labelled `document-metadata-v1` projections.
- **DocumentReference metadata only:** ID/version, Patient, author, optional Observation, filename, MIME type, original size, status, and timestamp. No inline Base64, decoded document bytes, narrative, or arbitrary extensions are persisted for documents.
- `sync_runs` and `sync_contracts`: sync provenance, counts, schema/projection versions, and collected resource types.
- Schema version **2** covers eight types. Existing four-type sync history remains readable as legacy version **1**, not complete eight-type history.

The Dashboard shows sync status/counts, Appointment status totals, heart-rate values and UCUM units, diagnoses by code/clinical status, document totals by MIME type, and reference resolution. Reports derive from local records; absent targets are marked unresolved rather than inferred.

Default files:

```text
.local/ducklake/metadata.ducklake
.local/ducklake/data/
.local/ducklake_poc/extensions/
```

Synchronization occurs only after clicking **Sync FHIR to DuckLake**. Opening the Dashboard initializes local tables if needed but does not collect HAPI data. All repository-root `.local/` artifacts, backups, and validation catalogs are ignored by Git.

## Installation and configuration

Use Python **3.11**. From the repository root:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
cp .env.example .env
```

For an existing `.venv` or `.env`, reuse it instead of overwriting local configuration. Dependencies are declared in `requirements.txt`: Streamlit, Neo4j, PyMongo, python-dotenv, psycopg, DuckDB, and requests. DuckDB is pinned to **1.5.2**. Streamlit **1.63.0** is the tested and declared version, pinned in `requirements.txt`.

Configure these actual environment variables without committing credentials:

| Variables | Purpose |
|---|---|
| `DB_NAME`, `DB_USER`, `DB_PASSWORD`, `DB_HOST`, `DB_PORT` | Retained PostgreSQL connection |
| `NEO4J_URI`, `NEO4J_USER`, `NEO4J_PASSWORD` | Legacy graph database |
| `MONGO_URI`, `MONGO_DB_NAME` | Legacy messaging database |
| `FHIR_BASE_URL` | Optional HAPI base URL override |

`.env.example` contains the legacy database variables; it currently omits `FHIR_BASE_URL`. If omitted from `.env`, the code defaults to:

```text
https://hapi-fhir.app.cloud.cbh.kth.se/fhir/
```

Live FHIR operations require network access. Legacy pages require the configured Neo4j/MongoDB services; FHIR pages do not require those services. The example uses local Neo4j port 7687 and MongoDB port 27017 with database `healthcare_messages`. To populate a dedicated legacy Neo4j database, manually execute `database/neo4j_seed.cypher` in Neo4j Browser. These seed statements write data; do not run them against unrelated databases.

Before using DuckLake, run the local synthetic persistence proof:

```bash
python -B scripts/ducklake_persistence_poc.py
```

Its first run downloads the official DuckLake extension into `.local/ducklake_poc/extensions/`; subsequent runs reuse the cache. It creates isolated proof catalogs and managed data without calling HAPI. Normal application storage loads the extension without automatically installing it.

Start Streamlit:

```bash
python -m streamlit run Menu.py
```

Open `http://localhost:8501`. Do not run multiple writers against the same local DuckLake mirror.

## Tests

Run automated tests from the repository root using the existing environment:

```bash
.venv/bin/python -B -m unittest discover -s tests -v
```

The tests in `tests/` cover mocked FHIR requests and Streamlit actions, conditional creation, project/ref validation, timestamps/DST, optimistic concurrency, attachment integrity, pagination, document projection, legacy sync compatibility, and actual isolated DuckLake persistence/rollback. They make no live HAPI requests. Storage tests write isolated temporary local catalogs and may leave artifacts for inspection. Last verified suite: **127 tests passed**.

Optional **live GET-only** integration check, run deliberately:

```bash
.venv/bin/python -B scripts/test_fhir_ducklake_integration.py
```

This collects from HAPI and writes a new isolated integration directory under `.local/ducklake/`; it does not refresh the default catalog. It compares collected resources/projections after reconnecting and repeated refreshes. It performs no HAPI writes.

## Suggested October 23 demonstration

1. Explain the three sidebar groups and separate legacy/FHIR/analytics layers.
2. Read existing synthetic Patient, Practitioner, and clinic affiliation records.
3. Show a booked Appointment and its Stockholm-local schedule.
4. Show a heart-rate Observation and an I10 Condition, explaining measurement versus diagnosis.
5. Explicitly load/download a synthetic attachment and show its Observation association.
6. Open DuckLake Dashboard, explain the snapshot timestamp, schema version, eight-type scope, and relationship/aggregate reports.
7. If a refresh is desired, click **Sync FHIR to DuckLake** once and verify completion. Demonstrate create/correct/resolve actions only intentionally on owned synthetic records; previews alone do not write.

## Known limitations

- FHIR CRUD lists/selectors generally load one search page. The DuckLake collector separately handles complete pagination.
- The FHIR model is intentionally limited: booked scheduling, scalar heart rate, confirmed I10 diagnoses, and small inline documents. Legacy free-text notes, messaging, and all historical attachments are not fully migrated.
- Conditional identifiers prevent repeated logical attempts, not independently entered duplicates or overlapping bookings.
- Pending write identities exist only in session memory. After session loss, investigate server state before repeating a write.
- Collection spans multiple GETs, not a single consistent server-wide snapshot. The mirror can become stale and updates are single-process/serialized.
- Seven full-resource mirrors may contain synthetic demographic fields; dashboard output is restricted. Document metadata itself should also be fictional.
- HAPI availability, server validation, and extension download access affect reproducibility. Local snapshot files are not included in Git; initialize and sync on a fresh machine.
