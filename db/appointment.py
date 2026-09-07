from db.connection import get_connection


def get_all_appointments():
    conn = get_connection()
    cur = conn.cursor()

    cur.execute("""
        SELECT
            a.appointment_id,
            a.appointment_date,
            a.appointment_time,
            p.patient_id,
            p.patient_name,
            d.doctor_id,
            d.doctor_name
        FROM appointment a
        JOIN patient p
            ON a.patient_id = p.patient_id
        JOIN doctor d
            ON a.doctor_id = d.doctor_id
        ORDER BY a.appointment_date, a.appointment_time;
    """)

    appointments = cur.fetchall()

    cur.close()
    conn.close()

    return appointments


def add_appointment(
    appointment_date,
    appointment_time,
    doctor_id,
    patient_id
):
    conn = get_connection()
    cur = conn.cursor()

    cur.execute("""
        INSERT INTO appointment (
            appointment_date,
            appointment_time,
            doctor_id,
            patient_id
        )
        VALUES (%s, %s, %s, %s);
    """, (
        appointment_date,
        appointment_time,
        doctor_id,
        patient_id
    ))

    conn.commit()

    cur.close()
    conn.close()


def update_appointment(
    appointment_id,
    appointment_date,
    appointment_time,
    doctor_id,
    patient_id
):
    conn = get_connection()
    cur = conn.cursor()

    cur.execute("""
        UPDATE appointment
        SET appointment_date = %s,
            appointment_time = %s,
            doctor_id = %s,
            patient_id = %s
        WHERE appointment_id = %s;
    """, (
        appointment_date,
        appointment_time,
        doctor_id,
        patient_id,
        appointment_id
    ))

    conn.commit()

    cur.close()
    conn.close()


def delete_appointment(appointment_id):
    conn = get_connection()
    cur = conn.cursor()

    cur.execute("""
        DELETE FROM appointment
        WHERE appointment_id = %s;
    """, (appointment_id,))

    conn.commit()

    cur.close()
    conn.close()