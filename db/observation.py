from db.connection import get_connection


def get_all_observations():
    conn = get_connection()
    cur = conn.cursor()

    cur.execute("""
        SELECT
            o.observation_id,
            o.observation_text,
            o.created_at,
            o.appointment_id,
            a.appointment_date,
            a.appointment_time,
            p.patient_name,
            d.doctor_name
        FROM observation o
        JOIN appointment a
            ON o.appointment_id = a.appointment_id
        JOIN patient p
            ON a.patient_id = p.patient_id
        JOIN doctor d
            ON a.doctor_id = d.doctor_id
        ORDER BY o.created_at DESC;
    """)

    observations = cur.fetchall()

    cur.close()
    conn.close()

    return observations


def add_observation(observation_text, appointment_id):
    conn = get_connection()
    cur = conn.cursor()

    cur.execute("""
        INSERT INTO observation (
            observation_text,
            appointment_id
        )
        VALUES (%s, %s)
        RETURNING observation_id;
    """, (
        observation_text,
        appointment_id,
    ))

    observation_id = cur.fetchone()[0]

    conn.commit()

    cur.close()
    conn.close()

    return observation_id


def update_observation(
    observation_id,
    observation_text
):
    conn = get_connection()
    cur = conn.cursor()

    cur.execute("""
        UPDATE observation
        SET observation_text = %s
        WHERE observation_id = %s;
    """, (
        observation_text,
        observation_id
    ))

    conn.commit()

    cur.close()
    conn.close()


def delete_observation(observation_id):
    conn = get_connection()
    cur = conn.cursor()

    cur.execute("""
        DELETE FROM observation
        WHERE observation_id = %s;
    """, (observation_id,))

    conn.commit()

    cur.close()
    conn.close()