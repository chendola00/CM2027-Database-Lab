from db.neo4j_connection import get_neo4j_driver


def get_all_doctors():
    driver = get_neo4j_driver()

    query = """
    MATCH (dep:Department)-[:HAS_DOCTOR]->(doc:Doctor)
    RETURN doc.doctor_id AS doctor_id,
           doc.doctor_name AS doctor_name,
           dep.department_id AS department_id
    ORDER BY doc.doctor_id
    """

    with driver.session() as session:
        result = session.run(query)

        doctors = [
            (
                record["doctor_id"],
                record["doctor_name"],
                record["department_id"]
            )
            for record in result
        ]

    driver.close()

    return doctors


def add_doctor(doctor_name, department_id):
    driver = get_neo4j_driver()

    query = """
    MATCH (dep:Department {department_id: $department_id})

    OPTIONAL MATCH (doc:Doctor)

    WITH dep, coalesce(max(doc.doctor_id), 0) + 1 AS new_id

    CREATE (new_doctor:Doctor {
        doctor_id: new_id,
        doctor_name: $doctor_name
    })

    CREATE (dep)-[:HAS_DOCTOR]->(new_doctor)

    RETURN new_doctor.doctor_id AS doctor_id
    """

    with driver.session() as session:
        result = session.run(
            query,
            doctor_name=doctor_name,
            department_id=department_id
        )

        record = result.single()

    driver.close()

    if record is None:
        raise ValueError("Department not found.")

    return record["doctor_id"]


def update_doctor(
    doctor_id,
    doctor_name,
    department_id
):
    driver = get_neo4j_driver()

    query = """
    MATCH (doc:Doctor {doctor_id: $doctor_id})
    MATCH (new_department:Department {
        department_id: $department_id
    })

    SET doc.doctor_name = $doctor_name

    WITH doc, new_department

    OPTIONAL MATCH
        (old_department:Department)-[r:HAS_DOCTOR]->(doc)

    DELETE r

    WITH doc, new_department

    MERGE (new_department)-[:HAS_DOCTOR]->(doc)
    """

    with driver.session() as session:
        session.run(
            query,
            doctor_id=doctor_id,
            doctor_name=doctor_name,
            department_id=department_id
        ).consume()

    driver.close()


def delete_doctor(doctor_id):
    driver = get_neo4j_driver()

    query = """
    MATCH (doc:Doctor {doctor_id: $doctor_id})

    OPTIONAL MATCH (doc)-[dependent_relationship]->()

    WITH doc,
         count(dependent_relationship) AS dependent_count

    WHERE dependent_count = 0

    OPTIONAL MATCH
        (:Department)-[department_relationship:HAS_DOCTOR]->(doc)

    DELETE department_relationship, doc

    RETURN count(doc) AS deleted_count
    """

    with driver.session() as session:
        result = session.run(
            query,
            doctor_id=doctor_id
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
            "Doctor cannot be deleted because other records are linked to it."
        )