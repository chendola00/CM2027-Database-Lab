from db.neo4j_connection import get_neo4j_driver


def get_all_observations():
    driver = get_neo4j_driver()

    query = """
    MATCH (p:Patient)-[:HAS_APPOINTMENT]->(a:Appointment)
    MATCH (d:Doctor)-[:HAS_APPOINTMENT]->(a)
    MATCH (a)-[:HAS_OBSERVATION]->(o:Observation)

    RETURN
        o.observation_id AS observation_id,
        o.observation_text AS observation_text,
        o.created_at AS created_at,
        a.appointment_id AS appointment_id,
        a.appointment_date AS appointment_date,
        a.appointment_time AS appointment_time,
        p.patient_name AS patient_name,
        d.doctor_name AS doctor_name

    ORDER BY o.created_at DESC
    """

    with driver.session() as session:
        result = session.run(query)

        observations = []

        for record in result:
            created_at = record["created_at"]
            appointment_date = record["appointment_date"]
            appointment_time = record["appointment_time"]

            if hasattr(created_at, "to_native"):
                created_at = created_at.to_native()

            if hasattr(appointment_date, "to_native"):
                appointment_date = appointment_date.to_native()

            if hasattr(appointment_time, "to_native"):
                appointment_time = appointment_time.to_native()

            observations.append(
                (
                    record["observation_id"],
                    record["observation_text"],
                    created_at,
                    record["appointment_id"],
                    appointment_date,
                    appointment_time,
                    record["patient_name"],
                    record["doctor_name"],
                )
            )

    driver.close()

    return observations


def add_observation(
    observation_text,
    appointment_id
):
    driver = get_neo4j_driver()

    query = """
    MATCH (a:Appointment {
        appointment_id: $appointment_id
    })

    OPTIONAL MATCH (o:Observation)

    WITH a,
         coalesce(max(o.observation_id), 0) + 1 AS new_id

    CREATE (new_observation:Observation {
        observation_id: new_id,
        observation_text: $observation_text,
        created_at: localdatetime()
    })

    CREATE (a)-[:HAS_OBSERVATION]->(new_observation)

    RETURN new_observation.observation_id AS observation_id
    """

    with driver.session() as session:
        result = session.run(
            query,
            observation_text=observation_text,
            appointment_id=appointment_id,
        )

        record = result.single()

    driver.close()

    if record is None:
        raise ValueError(
            "Appointment not found."
        )

    return record["observation_id"]


def update_observation(
    observation_id,
    observation_text
):
    driver = get_neo4j_driver()

    query = """
    MATCH (o:Observation {
        observation_id: $observation_id
    })

    SET o.observation_text = $observation_text
    """

    with driver.session() as session:
        session.run(
            query,
            observation_id=observation_id,
            observation_text=observation_text,
        ).consume()

    driver.close()


def delete_observation(observation_id):
    driver = get_neo4j_driver()

    query = """
    MATCH (o:Observation {
        observation_id: $observation_id
    })

    OPTIONAL MATCH (o)-[dependent_relationship]->()

    WITH o,
         count(dependent_relationship) AS dependent_count

    WHERE dependent_count = 0

    OPTIONAL MATCH
        (:Appointment)-[
            appointment_rel:HAS_OBSERVATION
        ]->(o)

    DELETE appointment_rel, o

    RETURN count(o) AS deleted_count
    """

    with driver.session() as session:
        result = session.run(
            query,
            observation_id=observation_id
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
            "Observation cannot be deleted because "
            "other records are linked to it."
        )