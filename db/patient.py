from db.neo4j_connection import get_neo4j_driver


def get_all_patients():
    driver = get_neo4j_driver()

    query = """
    MATCH (c:Clinic)-[:HAS_PATIENT]->(p:Patient)
    MATCH (d:Doctor)-[:TREATS]->(p)

    RETURN
        p.patient_id AS patient_id,
        p.patient_name AS patient_name,
        p.date_of_birth AS date_of_birth,
        c.clinic_id AS clinic_id,
        c.clinic_name AS clinic_name,
        d.doctor_id AS doctor_id,
        d.doctor_name AS doctor_name

    ORDER BY p.patient_id
    """

    with driver.session() as session:
        result = session.run(query)

        patients = []

        for record in result:
            dob = record["date_of_birth"]

            # Convert Neo4j Date to Python date
            if hasattr(dob, "to_native"):
                dob = dob.to_native()

            patients.append(
                (
                    record["patient_id"],
                    record["patient_name"],
                    dob,
                    record["clinic_id"],
                    record["clinic_name"],
                    record["doctor_id"],
                    record["doctor_name"],
                )
            )

    driver.close()

    return patients


def add_patient(
    patient_name,
    date_of_birth,
    clinic_id,
    doctor_id
):
    driver = get_neo4j_driver()

    query = """
    MATCH (c:Clinic {clinic_id: $clinic_id})
    MATCH (d:Doctor {doctor_id: $doctor_id})

    OPTIONAL MATCH (p:Patient)

    WITH c, d,
         coalesce(max(p.patient_id), 0) + 1 AS new_id

    CREATE (new_patient:Patient {
        patient_id: new_id,
        patient_name: $patient_name,
        date_of_birth: date($date_of_birth)
    })

    CREATE (c)-[:HAS_PATIENT]->(new_patient)
    CREATE (d)-[:TREATS]->(new_patient)

    RETURN new_patient.patient_id AS patient_id
    """

    with driver.session() as session:
        result = session.run(
            query,
            patient_name=patient_name,
            date_of_birth=date_of_birth.isoformat(),
            clinic_id=clinic_id,
            doctor_id=doctor_id,
        )

        record = result.single()

    driver.close()

    if record is None:
        raise ValueError(
            "Clinic or doctor not found."
        )

    return record["patient_id"]


def update_patient(
    patient_id,
    patient_name,
    date_of_birth,
    clinic_id,
    doctor_id
):
    driver = get_neo4j_driver()

    query = """
    MATCH (p:Patient {patient_id: $patient_id})
    MATCH (new_clinic:Clinic {clinic_id: $clinic_id})
    MATCH (new_doctor:Doctor {doctor_id: $doctor_id})

    SET p.patient_name = $patient_name,
        p.date_of_birth = date($date_of_birth)

    WITH p, new_clinic, new_doctor

    OPTIONAL MATCH
        (:Clinic)-[clinic_rel:HAS_PATIENT]->(p)

    DELETE clinic_rel

    WITH p, new_clinic, new_doctor

    OPTIONAL MATCH
        (:Doctor)-[doctor_rel:TREATS]->(p)

    DELETE doctor_rel

    WITH p, new_clinic, new_doctor

    MERGE (new_clinic)-[:HAS_PATIENT]->(p)
    MERGE (new_doctor)-[:TREATS]->(p)
    """

    with driver.session() as session:
        session.run(
            query,
            patient_id=patient_id,
            patient_name=patient_name,
            date_of_birth=date_of_birth.isoformat(),
            clinic_id=clinic_id,
            doctor_id=doctor_id,
        ).consume()

    driver.close()


def delete_patient(patient_id):
    driver = get_neo4j_driver()

    query = """
    MATCH (p:Patient {patient_id: $patient_id})

    OPTIONAL MATCH (p)-[dependent_relationship]->()

    WITH p,
         count(dependent_relationship) AS dependent_count

    WHERE dependent_count = 0

    OPTIONAL MATCH
        (:Clinic)-[clinic_rel:HAS_PATIENT]->(p)

    OPTIONAL MATCH
        (:Doctor)-[doctor_rel:TREATS]->(p)

    DELETE clinic_rel, doctor_rel, p

    RETURN count(p) AS deleted_count
    """

    with driver.session() as session:
        result = session.run(
            query,
            patient_id=patient_id
        )

        record = result.single()

    driver.close()

    deleted_count = (
        record["deleted_count"]
        if record is not None
        else 0
    )

    if deleted_count == 0:
        raise ValueError(
            "Patient cannot be deleted because other records are linked to it."
        )