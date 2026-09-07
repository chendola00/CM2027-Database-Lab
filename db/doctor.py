from db.connection import get_connection


def get_all_doctors():
    conn = get_connection()
    cur = conn.cursor()

    cur.execute("""
        SELECT doctor_id, doctor_name, department_id
        FROM doctor
        ORDER BY doctor_id;
    """)

    doctors = cur.fetchall()

    cur.close()
    conn.close()

    return doctors


def add_doctor(doctor_name, department_id):
    conn = get_connection()
    cur = conn.cursor()

    cur.execute("""
        INSERT INTO doctor (doctor_name, department_id)
        VALUES (%s, %s);
    """, (doctor_name, department_id))

    conn.commit()

    cur.close()
    conn.close()


def update_doctor(doctor_id, doctor_name, department_id):
    conn = get_connection()
    cur = conn.cursor()

    cur.execute("""
        UPDATE doctor
        SET doctor_name = %s,
            department_id = %s
        WHERE doctor_id = %s;
    """, (doctor_name, department_id, doctor_id))

    conn.commit()

    cur.close()
    conn.close()


def delete_doctor(doctor_id):
    conn = get_connection()
    cur = conn.cursor()

    cur.execute("""
        DELETE FROM doctor
        WHERE doctor_id = %s;
    """, (doctor_id,))

    conn.commit()

    cur.close()
    conn.close()