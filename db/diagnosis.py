from db.connection import get_connection


def get_all_diagnoses():
    conn = get_connection()
    cur = conn.cursor()

    cur.execute("""
        SELECT
            dg.diagnosis_id,
            dg.diagnosis_text,
            dg.observation_id,
            o.observation_text,
            a.appointment_date,
            p.patient_name,
            d.doctor_name
        FROM diagnosis dg
        JOIN observation o
            ON dg.observation_id = o.observation_id
        JOIN appointment a
            ON o.appointment_id = a.appointment_id
        JOIN patient p
            ON a.patient_id = p.patient_id
        JOIN doctor d
            ON a.doctor_id = d.doctor_id
        ORDER BY dg.diagnosis_id;
    """)

    diagnoses = cur.fetchall()

    cur.close()
    conn.close()

    return diagnoses


def add_diagnosis(diagnosis_text, observation_id):
    conn = get_connection()
    cur = conn.cursor()

    cur.execute("""
        INSERT INTO diagnosis (
            diagnosis_text,
            observation_id
        )
        VALUES (%s, %s);
    """, (
        diagnosis_text,
        observation_id,
    ))

    conn.commit()

    cur.close()
    conn.close()


def update_diagnosis(
    diagnosis_id,
    diagnosis_text,
    observation_id,
):
    conn = get_connection()
    cur = conn.cursor()

    cur.execute("""
        UPDATE diagnosis
        SET diagnosis_text = %s,
            observation_id = %s
        WHERE diagnosis_id = %s;
    """, (
        diagnosis_text,
        observation_id,
        diagnosis_id,
    ))

    conn.commit()

    cur.close()
    conn.close()


def delete_diagnosis(diagnosis_id):
    conn = get_connection()
    cur = conn.cursor()

    cur.execute("""
        DELETE FROM diagnosis
        WHERE diagnosis_id = %s;
    """, (diagnosis_id,))

    conn.commit()

    cur.close()
    conn.close()