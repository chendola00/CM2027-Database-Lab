from db.connection import get_connection


def get_all_departments():
    conn = get_connection()
    cur = conn.cursor()

    cur.execute("""
        SELECT department_id, department_name, clinic_id
        FROM department
        ORDER BY department_id;
    """)

    departments = cur.fetchall()

    cur.close()
    conn.close()

    return departments


def add_department(department_name, clinic_id):
    conn = get_connection()
    cur = conn.cursor()

    cur.execute("""
        INSERT INTO department (department_name, clinic_id)
        VALUES (%s, %s);
    """, (department_name, clinic_id))

    conn.commit()

    cur.close()
    conn.close()


def update_department(department_id, department_name, clinic_id):
    conn = get_connection()
    cur = conn.cursor()

    cur.execute("""
        UPDATE department
        SET department_name = %s,
            clinic_id = %s
        WHERE department_id = %s;
    """, (department_name, clinic_id, department_id))

    conn.commit()

    cur.close()
    conn.close()


def delete_department(department_id):
    conn = get_connection()
    cur = conn.cursor()

    cur.execute("""
        DELETE FROM department
        WHERE department_id = %s;
    """, (department_id,))

    conn.commit()

    cur.close()
    conn.close()