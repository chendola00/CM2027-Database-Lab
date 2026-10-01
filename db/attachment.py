from db.neo4j_connection import get_neo4j_driver


def get_attachments_by_observation(observation_id):
    driver = get_neo4j_driver()

    query = """
    MATCH (o:Observation {
        observation_id: $observation_id
    })-[:HAS_ATTACHMENT]->(a:Attachment)

    RETURN
        a.attachment_id AS attachment_id,
        a.attachment_name AS attachment_name,
        a.attachment_path AS attachment_path,
        a.attachment_type AS attachment_type,
        o.observation_id AS observation_id

    ORDER BY a.attachment_id
    """

    with driver.session() as session:
        result = session.run(
            query,
            observation_id=observation_id
        )

        attachments = [
            (
                record["attachment_id"],
                record["attachment_name"],
                record["attachment_path"],
                record["attachment_type"],
                record["observation_id"],
            )
            for record in result
        ]

    driver.close()

    return attachments


def add_attachment(
    attachment_name,
    attachment_path,
    attachment_type,
    observation_id
):
    driver = get_neo4j_driver()

    query = """
    MATCH (o:Observation {
        observation_id: $observation_id
    })

    OPTIONAL MATCH (a:Attachment)

    WITH o,
         coalesce(max(a.attachment_id), 0) + 1 AS new_id

    CREATE (new_attachment:Attachment {
        attachment_id: new_id,
        attachment_name: $attachment_name,
        attachment_path: $attachment_path,
        attachment_type: $attachment_type
    })

    CREATE (o)-[:HAS_ATTACHMENT]->(new_attachment)

    RETURN new_attachment.attachment_id AS attachment_id
    """

    with driver.session() as session:
        result = session.run(
            query,
            attachment_name=attachment_name,
            attachment_path=attachment_path,
            attachment_type=attachment_type,
            observation_id=observation_id,
        )

        record = result.single()

    driver.close()

    if record is None:
        raise ValueError(
            "Observation not found."
        )

    return record["attachment_id"]


def delete_attachment(attachment_id):
    driver = get_neo4j_driver()

    query = """
    MATCH (o:Observation)-[
        r:HAS_ATTACHMENT
    ]->(a:Attachment {
        attachment_id: $attachment_id
    })

    DELETE r, a
    """

    with driver.session() as session:
        session.run(
            query,
            attachment_id=attachment_id
        ).consume()

    driver.close()