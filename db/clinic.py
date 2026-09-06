from db.connection import get_connection


def get_all_clinics():
    conn = get_connection()
    cur = conn.cursor()

    cur.execute("""
        SELECT clinic_id, clinic_name, address
        FROM clinic
        ORDER BY clinic_id;
    """)

    clinics = cur.fetchall()

    cur.close()
    conn.close()

    return clinics


def add_clinic(clinic_name, address):
    conn = get_connection()
    cur = conn.cursor()

    cur.execute("""
        INSERT INTO clinic (clinic_name, address)
        VALUES (%s, %s);
    """, (clinic_name, address))

    conn.commit()

    cur.close()
    conn.close()


def update_clinic(clinic_id, clinic_name, address):
    conn = get_connection()
    cur = conn.cursor()

    cur.execute("""
        UPDATE clinic
        SET clinic_name = %s,
            address = %s
        WHERE clinic_id = %s;
    """, (clinic_name, address, clinic_id))

    conn.commit()

    cur.close()
    conn.close()


def delete_clinic(clinic_id):
    conn = get_connection()
    cur = conn.cursor()

    cur.execute("""
        DELETE FROM clinic
        WHERE clinic_id = %s;
    """, (clinic_id,))

    conn.commit()

    cur.close()
    conn.close()