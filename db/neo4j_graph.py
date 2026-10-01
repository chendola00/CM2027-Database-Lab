from db.neo4j_connection import get_neo4j_driver


def get_graph_statistics():
    driver = get_neo4j_driver()

    query = """
    MATCH (n)
    RETURN labels(n)[0] AS label, count(n) AS count
    ORDER BY label
    """

    with driver.session() as session:
        result = session.run(query)

        statistics = {
            record["label"]: record["count"]
            for record in result
        }

    driver.close()

    return statistics


def get_graph_patients():
    driver = get_neo4j_driver()

    query = """
    MATCH (p:Patient)
    RETURN p.patient_id AS patient_id,
           p.patient_name AS patient_name
    ORDER BY p.patient_id
    """

    with driver.session() as session:
        result = session.run(query)

        patients = [
            {
                "patient_id": record["patient_id"],
                "patient_name": record["patient_name"]
            }
            for record in result
        ]

    driver.close()

    return patients


def get_patient_path(patient_id):
    driver = get_neo4j_driver()

    query = """
    MATCH (p:Patient {patient_id: $patient_id})

    MATCH (c:Clinic)-[:HAS_PATIENT]->(p)

    MATCH (dep:Department)-[:HAS_DOCTOR]->(doc:Doctor)
          -[:TREATS]->(p)

    OPTIONAL MATCH (p)-[:HAS_APPOINTMENT]->(a:Appointment)

    OPTIONAL MATCH (a)-[:HAS_OBSERVATION]->(o:Observation)

    OPTIONAL MATCH (o)-[:HAS_DIAGNOSIS]->(d:Diagnosis)

    OPTIONAL MATCH (o)-[:HAS_ATTACHMENT]->(att:Attachment)

    RETURN
        c.clinic_name AS clinic,
        dep.department_name AS department,
        doc.doctor_name AS doctor,
        p.patient_name AS patient,
        a.appointment_id AS appointment_id,
        a.appointment_date AS appointment_date,
        o.observation_id AS observation_id,
        o.observation_text AS observation,
        collect(DISTINCT d.diagnosis_text) AS diagnoses,
        collect(
            DISTINCT CASE
                WHEN att IS NOT NULL THEN {
                    attachment_id: att.attachment_id,
                    attachment_name: att.attachment_name,
                    attachment_type: att.attachment_type
                }
                ELSE NULL
            END
        ) AS attachments

    ORDER BY appointment_id, observation_id
    """

    with driver.session() as session:
        result = session.run(
            query,
            patient_id=patient_id
        )

        records = [record.data() for record in result]

    driver.close()

    return records