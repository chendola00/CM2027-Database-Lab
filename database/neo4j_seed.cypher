// ---constraints---

CREATE CONSTRAINT clinic_id_unique IF NOT EXISTS
FOR (c:Clinic)
REQUIRE c.clinic_id IS UNIQUE;

CREATE CONSTRAINT department_id_unique IF NOT EXISTS
FOR (d:Department)
REQUIRE d.department_id IS UNIQUE;

CREATE CONSTRAINT doctor_id_unique IF NOT EXISTS
FOR (d:Doctor)
REQUIRE d.doctor_id IS UNIQUE;

CREATE CONSTRAINT patient_id_unique IF NOT EXISTS
FOR (p:Patient)
REQUIRE p.patient_id IS UNIQUE;

CREATE CONSTRAINT appointment_id_unique IF NOT EXISTS
FOR (a:Appointment)
REQUIRE a.appointment_id IS UNIQUE;

CREATE CONSTRAINT observation_id_unique IF NOT EXISTS
FOR (o:Observation)
REQUIRE o.observation_id IS UNIQUE;

CREATE CONSTRAINT diagnosis_id_unique IF NOT EXISTS
FOR (d:Diagnosis)
REQUIRE d.diagnosis_id IS UNIQUE;

CREATE CONSTRAINT attachment_id_unique IF NOT EXISTS
FOR (a:Attachment)
REQUIRE a.attachment_id IS UNIQUE;


// ---clinics---

MERGE (c1:Clinic {clinic_id: 1})
SET c1.clinic_name = "KTH Health Center",
    c1.address = "Brinellvägen 8, Stockholm";

MERGE (c2:Clinic {clinic_id: 2})
SET c2.clinic_name = "City Medical Clinic",
    c2.address = "Sveavägen 20, Stockholm";


// ---departments---

MERGE (d1:Department {department_id: 1})
SET d1.department_name = "Cardiology";

MERGE (d2:Department {department_id: 2})
SET d2.department_name = "Neurology";

MERGE (d3:Department {department_id: 3})
SET d3.department_name = "General Medicine";


// ---clinic -> department relationships---

MATCH (c:Clinic {clinic_id: 1})
MATCH (d:Department {department_id: 1})
MERGE (c)-[:HAS_DEPARTMENT]->(d);

MATCH (c:Clinic {clinic_id: 1})
MATCH (d:Department {department_id: 2})
MERGE (c)-[:HAS_DEPARTMENT]->(d);

MATCH (c:Clinic {clinic_id: 2})
MATCH (d:Department {department_id: 3})
MERGE (c)-[:HAS_DEPARTMENT]->(d);


// ---doctors---

MERGE (doc1:Doctor {doctor_id: 1})
SET doc1.doctor_name = "Anna Andersson";

MERGE (doc2:Doctor {doctor_id: 2})
SET doc2.doctor_name = "Erik Svensson";

MERGE (doc3:Doctor {doctor_id: 3})
SET doc3.doctor_name = "Maria Lindberg";

MERGE (doc4:Doctor {doctor_id: 4})
SET doc4.doctor_name = "Johan Nilsson";


// ---department -> doctor relationships---

MATCH (dep:Department {department_id: 1})
MATCH (doc:Doctor {doctor_id: 1})
MERGE (dep)-[:HAS_DOCTOR]->(doc);

MATCH (dep:Department {department_id: 1})
MATCH (doc:Doctor {doctor_id: 2})
MERGE (dep)-[:HAS_DOCTOR]->(doc);

MATCH (dep:Department {department_id: 2})
MATCH (doc:Doctor {doctor_id: 3})
MERGE (dep)-[:HAS_DOCTOR]->(doc);

MATCH (dep:Department {department_id: 3})
MATCH (doc:Doctor {doctor_id: 4})
MERGE (dep)-[:HAS_DOCTOR]->(doc);


// ---patients---

MERGE (p1:Patient {patient_id: 1})
SET p1.patient_name = "Alice Johnson",
    p1.date_of_birth = date("1990-04-12");

MERGE (p2:Patient {patient_id: 2})
SET p2.patient_name = "Bob Smith",
    p2.date_of_birth = date("1985-09-23");

MERGE (p3:Patient {patient_id: 3})
SET p3.patient_name = "Clara Wilson",
    p3.date_of_birth = date("2001-01-15");

MERGE (p4:Patient {patient_id: 4})
SET p4.patient_name = "David Brown",
    p4.date_of_birth = date("1978-06-30");


// ---clinic -> patient relationships---

MATCH (c:Clinic {clinic_id: 1})
MATCH (p:Patient {patient_id: 1})
MERGE (c)-[:HAS_PATIENT]->(p);

MATCH (c:Clinic {clinic_id: 1})
MATCH (p:Patient {patient_id: 2})
MERGE (c)-[:HAS_PATIENT]->(p);

MATCH (c:Clinic {clinic_id: 1})
MATCH (p:Patient {patient_id: 3})
MERGE (c)-[:HAS_PATIENT]->(p);

MATCH (c:Clinic {clinic_id: 2})
MATCH (p:Patient {patient_id: 4})
MERGE (c)-[:HAS_PATIENT]->(p);


// ---doctor -> patient relationships

MATCH (doc:Doctor {doctor_id: 1})
MATCH (p:Patient {patient_id: 1})
MERGE (doc)-[:TREATS]->(p);

MATCH (doc:Doctor {doctor_id: 2})
MATCH (p:Patient {patient_id: 2})
MERGE (doc)-[:TREATS]->(p);

MATCH (doc:Doctor {doctor_id: 3})
MATCH (p:Patient {patient_id: 3})
MERGE (doc)-[:TREATS]->(p);

MATCH (doc:Doctor {doctor_id: 4})
MATCH (p:Patient {patient_id: 4})
MERGE (doc)-[:TREATS]->(p);


// ---appointments---

MERGE (a1:Appointment {appointment_id: 1})
SET a1.appointment_date = date("2026-09-01"),
    a1.appointment_time = time("09:00");

MERGE (a2:Appointment {appointment_id: 2})
SET a2.appointment_date = date("2026-09-02"),
    a2.appointment_time = time("10:30");

MERGE (a3:Appointment {appointment_id: 3})
SET a3.appointment_date = date("2026-09-03"),
    a3.appointment_time = time("14:00");

MERGE (a4:Appointment {appointment_id: 4})
SET a4.appointment_date = date("2026-09-04"),
    a4.appointment_time = time("11:15");


// ---doctor -> appointment relationships---

MATCH (doc:Doctor {doctor_id: 1})
MATCH (a:Appointment {appointment_id: 1})
MERGE (doc)-[:HAS_APPOINTMENT]->(a);

MATCH (doc:Doctor {doctor_id: 2})
MATCH (a:Appointment {appointment_id: 2})
MERGE (doc)-[:HAS_APPOINTMENT]->(a);

MATCH (doc:Doctor {doctor_id: 3})
MATCH (a:Appointment {appointment_id: 3})
MERGE (doc)-[:HAS_APPOINTMENT]->(a);

MATCH (doc:Doctor {doctor_id: 4})
MATCH (a:Appointment {appointment_id: 4})
MERGE (doc)-[:HAS_APPOINTMENT]->(a);


// ---patient -> appointment relationships---

MATCH (p:Patient {patient_id: 1})
MATCH (a:Appointment {appointment_id: 1})
MERGE (p)-[:HAS_APPOINTMENT]->(a);

MATCH (p:Patient {patient_id: 2})
MATCH (a:Appointment {appointment_id: 2})
MERGE (p)-[:HAS_APPOINTMENT]->(a);

MATCH (p:Patient {patient_id: 3})
MATCH (a:Appointment {appointment_id: 3})
MERGE (p)-[:HAS_APPOINTMENT]->(a);

MATCH (p:Patient {patient_id: 4})
MATCH (a:Appointment {appointment_id: 4})
MERGE (p)-[:HAS_APPOINTMENT]->(a);


// ---observations---

MERGE (o1:Observation {observation_id: 1})
SET o1.observation_text =
    "Patient reports intermittent chest pain during physical activity.",
    o1.created_at = localdatetime("2026-09-01T09:30:00");

MERGE (o2:Observation {observation_id: 2})
SET o2.observation_text =
    "Blood pressure measured at 145/90 mmHg during the same visit.",
    o2.created_at = localdatetime("2026-09-01T09:35:00");

MERGE (o3:Observation {observation_id: 3})
SET o3.observation_text =
    "Patient reports persistent cough and mild shortness of breath for several days.",
    o3.created_at = localdatetime("2026-09-02T10:50:00");

MERGE (o4:Observation {observation_id: 4})
SET o4.observation_text =
    "Patient reports recurring headaches over the past two weeks.",
    o4.created_at = localdatetime("2026-09-03T14:20:00");

MERGE (o5:Observation {observation_id: 5})
SET o5.observation_text =
    "Patient reports lower back pain after physical activity without radiating pain.",
    o5.created_at = localdatetime("2026-09-04T11:35:00");


// ---appointment -> observation relationships---

MATCH (a:Appointment {appointment_id: 1})
MATCH (o:Observation {observation_id: 1})
MERGE (a)-[:HAS_OBSERVATION]->(o);

MATCH (a:Appointment {appointment_id: 1})
MATCH (o:Observation {observation_id: 2})
MERGE (a)-[:HAS_OBSERVATION]->(o);

MATCH (a:Appointment {appointment_id: 2})
MATCH (o:Observation {observation_id: 3})
MERGE (a)-[:HAS_OBSERVATION]->(o);

MATCH (a:Appointment {appointment_id: 3})
MATCH (o:Observation {observation_id: 4})
MERGE (a)-[:HAS_OBSERVATION]->(o);

MATCH (a:Appointment {appointment_id: 4})
MATCH (o:Observation {observation_id: 5})
MERGE (a)-[:HAS_OBSERVATION]->(o);


// ---diagnoses---

MERGE (d1:Diagnosis {diagnosis_id: 1})
SET d1.diagnosis_text = "Suspected stable angina";

MERGE (d2:Diagnosis {diagnosis_id: 2})
SET d2.diagnosis_text = "Exercise-induced chest pain";

MERGE (d3:Diagnosis {diagnosis_id: 3})
SET d3.diagnosis_text = "Elevated blood pressure";

MERGE (d4:Diagnosis {diagnosis_id: 4})
SET d4.diagnosis_text = "Upper respiratory infection";

MERGE (d5:Diagnosis {diagnosis_id: 5})
SET d5.diagnosis_text = "Tension headache";

MERGE (d6:Diagnosis {diagnosis_id: 6})
SET d6.diagnosis_text = "Possible migraine";

MERGE (d7:Diagnosis {diagnosis_id: 7})
SET d7.diagnosis_text = "Lumbar muscle strain";


// ---observation -> diagnosis relationships---

MATCH (o:Observation {observation_id: 1})
MATCH (d:Diagnosis {diagnosis_id: 1})
MERGE (o)-[:HAS_DIAGNOSIS]->(d);

MATCH (o:Observation {observation_id: 1})
MATCH (d:Diagnosis {diagnosis_id: 2})
MERGE (o)-[:HAS_DIAGNOSIS]->(d);

MATCH (o:Observation {observation_id: 2})
MATCH (d:Diagnosis {diagnosis_id: 3})
MERGE (o)-[:HAS_DIAGNOSIS]->(d);

MATCH (o:Observation {observation_id: 3})
MATCH (d:Diagnosis {diagnosis_id: 4})
MERGE (o)-[:HAS_DIAGNOSIS]->(d);

MATCH (o:Observation {observation_id: 4})
MATCH (d:Diagnosis {diagnosis_id: 5})
MERGE (o)-[:HAS_DIAGNOSIS]->(d);

MATCH (o:Observation {observation_id: 4})
MATCH (d:Diagnosis {diagnosis_id: 6})
MERGE (o)-[:HAS_DIAGNOSIS]->(d);

MATCH (o:Observation {observation_id: 5})
MATCH (d:Diagnosis {diagnosis_id: 7})
MERGE (o)-[:HAS_DIAGNOSIS]->(d);