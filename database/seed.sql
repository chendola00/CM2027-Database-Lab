-- Seed data

-- Clinic
INSERT INTO clinic (clinic_name, address)
VALUES
    ('KTH Health Center', 'Brinellvägen 8, Stockholm'),
    ('City Medical Clinic', 'Sveavägen 20, Stockholm');


-- Department
INSERT INTO department (department_name, clinic_id)
VALUES
    ('Cardiology', 1),
    ('Neurology', 1),
    ('General Medicine', 2);


-- Doctor
INSERT INTO doctor (doctor_name, department_id)
VALUES
    ('Anna Andersson', 1),
    ('Erik Svensson', 1),
    ('Maria Lindberg', 2),
    ('Johan Nilsson', 3);


-- Patient
INSERT INTO patient (
    patient_name,
    date_of_birth,
    clinic_id,
    doctor_id
)
VALUES
    ('Alice Johnson', '1990-04-12', 1, 1),
    ('Bob Smith', '1985-09-23', 1, 2),
    ('Clara Wilson', '2001-01-15', 1, 3),
    ('David Brown', '1978-06-30', 2, 4);


-- Appointment
INSERT INTO appointment (
    appointment_date,
    appointment_time,
    doctor_id,
    patient_id
)
VALUES
    ('2026-09-01', '09:00', 1, 1),
    ('2026-09-02', '10:30', 2, 2),
    ('2026-09-03', '14:00', 3, 3),
    ('2026-09-04', '11:15', 4, 4);


-- Observation
INSERT INTO observation (
    observation_text,
    created_at,
    appointment_id
)
VALUES
    (
        'Patient reports intermittent chest pain during physical activity.',
        '2026-09-01 09:30:00',
        1
    ),
    (
        'Blood pressure measured at 145/90 mmHg.',
        '2026-09-01 09:35:00',
        1
    ),
    (
        'Patient reports recurring headaches over the past two weeks.',
        '2026-09-03 14:20:00',
        3
    );


-- Diagnosis
INSERT INTO diagnosis (
    diagnosis_text,
    observation_id
)
VALUES
    ('Suspected stable angina', 1),
    ('Hypertension', 2),
    ('Migraine', 3);


-- Attachment
INSERT INTO attachment (
    attachment_name,
    attachment_path,
    attachment_type,
    observation_id
)
VALUES
    (
        'ecg_example.png',
        'uploads/ecg_example.png',
        'image/png',
        1
    ),
    (
        'blood_pressure_report.pdf',
        'uploads/blood_pressure_report.pdf',
        'application/pdf',
        2
    );