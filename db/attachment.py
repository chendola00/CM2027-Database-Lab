from db.connection import get_connection


def get_attachments_by_observation(observation_id):
    conn = get_connection()
    cur = conn.cursor()

    cur.execute("""
        SELECT
            attachment_id,
            attachment_name,
            attachment_path,
            attachment_type,
            observation_id
        FROM attachment
        WHERE observation_id = %s
        ORDER BY attachment_id;
    """, (observation_id,))

    attachments = cur.fetchall()

    cur.close()
    conn.close()

    return attachments


def add_attachment(
    attachment_name,
    attachment_path,
    attachment_type,
    observation_id
):
    conn = get_connection()
    cur = conn.cursor()

    cur.execute("""
        INSERT INTO attachment (
            attachment_name,
            attachment_path,
            attachment_type,
            observation_id
        )
        VALUES (%s, %s, %s, %s);
    """, (
        attachment_name,
        attachment_path,
        attachment_type,
        observation_id
    ))

    conn.commit()

    cur.close()
    conn.close()


def delete_attachment(attachment_id):
    conn = get_connection()
    cur = conn.cursor()

    cur.execute("""
        DELETE FROM attachment
        WHERE attachment_id = %s;
    """, (attachment_id,))

    conn.commit()

    cur.close()
    conn.close()