from db.neo4j_connection import get_neo4j_driver


def get_all_departments():
    driver = get_neo4j_driver()

    query = """
    MATCH (c:Clinic)-[:HAS_DEPARTMENT]->(d:Department)
    RETURN d.department_id AS department_id,
           d.department_name AS department_name,
           c.clinic_id AS clinic_id
    ORDER BY d.department_id
    """

    with driver.session() as session:
        result = session.run(query)

        departments = [
            (
                record["department_id"],
                record["department_name"],
                record["clinic_id"]
            )
            for record in result
        ]

    driver.close()

    return departments


def add_department(department_name, clinic_id):
    driver = get_neo4j_driver()

    query = """
    MATCH (c:Clinic {clinic_id: $clinic_id})

    OPTIONAL MATCH (d:Department)

    WITH c, coalesce(max(d.department_id), 0) + 1 AS new_id

    CREATE (new_department:Department {
        department_id: new_id,
        department_name: $department_name
    })

    CREATE (c)-[:HAS_DEPARTMENT]->(new_department)

    RETURN new_department.department_id AS department_id
    """

    with driver.session() as session:
        result = session.run(
            query,
            department_name=department_name,
            clinic_id=clinic_id
        )

        record = result.single()

    driver.close()

    if record is None:
        raise ValueError("Clinic not found.")

    return record["department_id"]


def update_department(
    department_id,
    department_name,
    clinic_id
):
    driver = get_neo4j_driver()

    query = """
    MATCH (d:Department {department_id: $department_id})
    MATCH (new_clinic:Clinic {clinic_id: $clinic_id})

    SET d.department_name = $department_name

    WITH d, new_clinic

    OPTIONAL MATCH (old_clinic:Clinic)-[r:HAS_DEPARTMENT]->(d)

    DELETE r

    WITH d, new_clinic

    MERGE (new_clinic)-[:HAS_DEPARTMENT]->(d)
    """

    with driver.session() as session:
        session.run(
            query,
            department_id=department_id,
            department_name=department_name,
            clinic_id=clinic_id
        ).consume()

    driver.close()


def delete_department(department_id):
    driver = get_neo4j_driver()

    query = """
    MATCH (d:Department {department_id: $department_id})

    OPTIONAL MATCH (d)-[dependent_relationship]->()
    WHERE type(dependent_relationship) <> 'HAS_DEPARTMENT'

    WITH d, count(dependent_relationship) AS dependent_count

    WHERE dependent_count = 0

    OPTIONAL MATCH (:Clinic)-[clinic_relationship:HAS_DEPARTMENT]->(d)

    DELETE clinic_relationship, d

    RETURN count(d) AS deleted_count
    """

    with driver.session() as session:
        result = session.run(
            query,
            department_id=department_id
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
            "Department cannot be deleted because other records are linked to it."
        )