from db.connection import get_connection


def get_all_patients():
    conn = get_connection()
    cur = conn.cursor()

    cur.execute("""
        SELECT
            p.patient_id,
            p.patient_name,
            p.date_of_birth,
            p.clinic_id,
            c.clinic_name,
            p.doctor_id,
            d.doctor_name
        FROM patient p
        JOIN clinic c
            ON p.clinic_id = c.clinic_id
        JOIN doctor d
            ON p.doctor_id = d.doctor_id
        ORDER BY p.patient_id;
    """)

    patients = cur.fetchall()

    cur.close()
    conn.close()

    return patients


def add_patient(
    patient_name,
    date_of_birth,
    clinic_id,
    doctor_id
):
    conn = get_connection()
    cur = conn.cursor()

    cur.execute("""
        INSERT INTO patient (
            patient_name,
            date_of_birth,
            clinic_id,
            doctor_id
        )
        VALUES (%s, %s, %s, %s);
    """, (
        patient_name,
        date_of_birth,
        clinic_id,
        doctor_id
    ))

    conn.commit()

    cur.close()
    conn.close()


def update_patient(
    patient_id,
    patient_name,
    date_of_birth,
    clinic_id,
    doctor_id
):
    conn = get_connection()
    cur = conn.cursor()

    cur.execute("""
        UPDATE patient
        SET patient_name = %s,
            date_of_birth = %s,
            clinic_id = %s,
            doctor_id = %s
        WHERE patient_id = %s;
    """, (
        patient_name,
        date_of_birth,
        clinic_id,
        doctor_id,
        patient_id
    ))

    conn.commit()

    cur.close()
    conn.close()


def delete_patient(patient_id):
    conn = get_connection()
    cur = conn.cursor()

    cur.execute("""
        DELETE FROM patient
        WHERE patient_id = %s;
    """, (patient_id,))

    conn.commit()

    cur.close()
    conn.close()