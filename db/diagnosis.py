from db.neo4j_connection import get_neo4j_driver


def get_all_diagnoses():
    driver = get_neo4j_driver()

    query = """
    MATCH (p:Patient)-[:HAS_APPOINTMENT]->(a:Appointment)
    MATCH (d:Doctor)-[:HAS_APPOINTMENT]->(a)
    MATCH (a)-[:HAS_OBSERVATION]->(o:Observation)
    MATCH (o)-[:HAS_DIAGNOSIS]->(dg:Diagnosis)

    RETURN
        dg.diagnosis_id AS diagnosis_id,
        dg.diagnosis_text AS diagnosis_text,
        o.observation_id AS observation_id,
        o.observation_text AS observation_text,
        a.appointment_date AS appointment_date,
        p.patient_name AS patient_name,
        d.doctor_name AS doctor_name

    ORDER BY dg.diagnosis_id
    """

    with driver.session() as session:
        result = session.run(query)

        diagnoses = []

        for record in result:
            appointment_date = record["appointment_date"]

            if hasattr(appointment_date, "to_native"):
                appointment_date = appointment_date.to_native()

            diagnoses.append(
                (
                    record["diagnosis_id"],
                    record["diagnosis_text"],
                    record["observation_id"],
                    record["observation_text"],
                    appointment_date,
                    record["patient_name"],
                    record["doctor_name"],
                )
            )

    driver.close()

    return diagnoses


def add_diagnosis(
    diagnosis_text,
    observation_id
):
    driver = get_neo4j_driver()

    query = """
    MATCH (o:Observation {
        observation_id: $observation_id
    })

    OPTIONAL MATCH (dg:Diagnosis)

    WITH o,
         coalesce(max(dg.diagnosis_id), 0) + 1 AS new_id

    CREATE (new_diagnosis:Diagnosis {
        diagnosis_id: new_id,
        diagnosis_text: $diagnosis_text
    })

    CREATE (o)-[:HAS_DIAGNOSIS]->(new_diagnosis)

    RETURN new_diagnosis.diagnosis_id AS diagnosis_id
    """

    with driver.session() as session:
        result = session.run(
            query,
            diagnosis_text=diagnosis_text,
            observation_id=observation_id,
        )

        record = result.single()

    driver.close()

    if record is None:
        raise ValueError(
            "Observation not found."
        )

    return record["diagnosis_id"]


def update_diagnosis(
    diagnosis_id,
    diagnosis_text,
    observation_id,
):
    driver = get_neo4j_driver()

    query = """
    MATCH (dg:Diagnosis {
        diagnosis_id: $diagnosis_id
    })

    MATCH (new_observation:Observation {
        observation_id: $observation_id
    })

    SET dg.diagnosis_text = $diagnosis_text

    WITH dg, new_observation

    OPTIONAL MATCH
        (:Observation)-[
            old_rel:HAS_DIAGNOSIS
        ]->(dg)

    DELETE old_rel

    WITH dg, new_observation

    MERGE (new_observation)-[:HAS_DIAGNOSIS]->(dg)
    """

    with driver.session() as session:
        session.run(
            query,
            diagnosis_id=diagnosis_id,
            diagnosis_text=diagnosis_text,
            observation_id=observation_id,
        ).consume()

    driver.close()


def delete_diagnosis(diagnosis_id):
    driver = get_neo4j_driver()

    query = """
    MATCH (dg:Diagnosis {
        diagnosis_id: $diagnosis_id
    })

    OPTIONAL MATCH
        (:Observation)-[
            r:HAS_DIAGNOSIS
        ]->(dg)

    DELETE r, dg
    """

    with driver.session() as session:
        session.run(
            query,
            diagnosis_id=diagnosis_id
        ).consume()

    driver.close()