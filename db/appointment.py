from db.neo4j_connection import get_neo4j_driver


def get_all_appointments():
    driver = get_neo4j_driver()

    query = """
    MATCH (p:Patient)-[:HAS_APPOINTMENT]->(a:Appointment)
    MATCH (d:Doctor)-[:HAS_APPOINTMENT]->(a)

    RETURN
        a.appointment_id AS appointment_id,
        a.appointment_date AS appointment_date,
        a.appointment_time AS appointment_time,
        p.patient_id AS patient_id,
        p.patient_name AS patient_name,
        d.doctor_id AS doctor_id,
        d.doctor_name AS doctor_name

    ORDER BY a.appointment_date, a.appointment_time
    """

    with driver.session() as session:
        result = session.run(query)

        appointments = []

        for record in result:
            appointment_date = record["appointment_date"]
            appointment_time = record["appointment_time"]

            # Convert Neo4j Date/Time to Python date/time
            if hasattr(appointment_date, "to_native"):
                appointment_date = appointment_date.to_native()

            if hasattr(appointment_time, "to_native"):
                appointment_time = appointment_time.to_native()

            appointments.append(
                (
                    record["appointment_id"],
                    appointment_date,
                    appointment_time,
                    record["patient_id"],
                    record["patient_name"],
                    record["doctor_id"],
                    record["doctor_name"],
                )
            )

    driver.close()

    return appointments


def add_appointment(
    appointment_date,
    appointment_time,
    doctor_id,
    patient_id
):
    driver = get_neo4j_driver()

    query = """
    MATCH (d:Doctor {doctor_id: $doctor_id})
    MATCH (p:Patient {patient_id: $patient_id})

    OPTIONAL MATCH (a:Appointment)

    WITH d, p,
         coalesce(max(a.appointment_id), 0) + 1 AS new_id

    CREATE (new_appointment:Appointment {
        appointment_id: new_id,
        appointment_date: date($appointment_date),
        appointment_time: time($appointment_time)
    })

    CREATE (d)-[:HAS_APPOINTMENT]->(new_appointment)
    CREATE (p)-[:HAS_APPOINTMENT]->(new_appointment)

    RETURN new_appointment.appointment_id AS appointment_id
    """

    with driver.session() as session:
        result = session.run(
            query,
            appointment_date=appointment_date.isoformat(),
            appointment_time=appointment_time.isoformat(),
            doctor_id=doctor_id,
            patient_id=patient_id,
        )

        record = result.single()

    driver.close()

    if record is None:
        raise ValueError(
            "Doctor or patient not found."
        )

    return record["appointment_id"]


def update_appointment(
    appointment_id,
    appointment_date,
    appointment_time,
    doctor_id,
    patient_id
):
    driver = get_neo4j_driver()

    query = """
    MATCH (a:Appointment {appointment_id: $appointment_id})
    MATCH (new_doctor:Doctor {doctor_id: $doctor_id})
    MATCH (new_patient:Patient {patient_id: $patient_id})

    SET a.appointment_date = date($appointment_date),
        a.appointment_time = time($appointment_time)

    WITH a, new_doctor, new_patient

    OPTIONAL MATCH
        (:Doctor)-[doctor_rel:HAS_APPOINTMENT]->(a)

    DELETE doctor_rel

    WITH a, new_doctor, new_patient

    OPTIONAL MATCH
        (:Patient)-[patient_rel:HAS_APPOINTMENT]->(a)

    DELETE patient_rel

    WITH a, new_doctor, new_patient

    MERGE (new_doctor)-[:HAS_APPOINTMENT]->(a)
    MERGE (new_patient)-[:HAS_APPOINTMENT]->(a)
    """

    with driver.session() as session:
        session.run(
            query,
            appointment_id=appointment_id,
            appointment_date=appointment_date.isoformat(),
            appointment_time=appointment_time.isoformat(),
            doctor_id=doctor_id,
            patient_id=patient_id,
        ).consume()

    driver.close()


def delete_appointment(appointment_id):
    driver = get_neo4j_driver()

    query = """
    MATCH (a:Appointment {appointment_id: $appointment_id})

    OPTIONAL MATCH (a)-[dependent_relationship]->()

    WITH a,
         count(dependent_relationship) AS dependent_count

    WHERE dependent_count = 0

    OPTIONAL MATCH
        (:Doctor)-[doctor_rel:HAS_APPOINTMENT]->(a)

    OPTIONAL MATCH
        (:Patient)-[patient_rel:HAS_APPOINTMENT]->(a)

    DELETE doctor_rel, patient_rel, a

    RETURN count(a) AS deleted_count
    """

    with driver.session() as session:
        result = session.run(
            query,
            appointment_id=appointment_id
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
            "Appointment cannot be deleted because other records are linked to it."
        )