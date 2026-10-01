from db.neo4j_connection import get_neo4j_driver


def get_all_clinics():
    driver = get_neo4j_driver()

    query = """
    MATCH (c:Clinic)
    RETURN c.clinic_id AS clinic_id,
           c.clinic_name AS clinic_name,
           c.address AS address
    ORDER BY c.clinic_id
    """

    with driver.session() as session:
        result = session.run(query)

        clinics = [
            (
                record["clinic_id"],
                record["clinic_name"],
                record["address"]
            )
            for record in result
        ]

    driver.close()

    return clinics


def add_clinic(clinic_name, address):
    driver = get_neo4j_driver()

    query = """
    OPTIONAL MATCH (c:Clinic)

    WITH coalesce(max(c.clinic_id), 0) + 1 AS new_id

    CREATE (new_clinic:Clinic {
        clinic_id: new_id,
        clinic_name: $clinic_name,
        address: $address
    })

    RETURN new_clinic.clinic_id AS clinic_id
    """

    with driver.session() as session:
        result = session.run(
            query,
            clinic_name=clinic_name,
            address=address
        )

        clinic_id = result.single()["clinic_id"]

    driver.close()

    return clinic_id


def update_clinic(clinic_id, clinic_name, address):
    driver = get_neo4j_driver()

    query = """
    MATCH (c:Clinic {clinic_id: $clinic_id})

    SET c.clinic_name = $clinic_name,
        c.address = $address
    """

    with driver.session() as session:
        session.run(
            query,
            clinic_id=clinic_id,
            clinic_name=clinic_name,
            address=address
        ).consume()

    driver.close()


def delete_clinic(clinic_id):
    driver = get_neo4j_driver()

    query = """
    MATCH (c:Clinic {clinic_id: $clinic_id})

    OPTIONAL MATCH (c)-[r]-()

    WITH c, count(r) AS relationship_count

    WHERE relationship_count = 0

    DELETE c

    RETURN count(c) AS deleted_count
    """

    with driver.session() as session:
        result = session.run(
            query,
            clinic_id=clinic_id
        )

        deleted_count = result.single()["deleted_count"]

    driver.close()

    if deleted_count == 0:
        raise ValueError(
            "Clinic cannot be deleted because other records are linked to it."
        )