-- Clinic
CREATE TABLE clinic (
    clinic_id SERIAL PRIMARY KEY,
    clinic_name VARCHAR(100) NOT NULL,
    address VARCHAR(200) NOT NULL
);

-- Department
CREATE TABLE department (
    department_id SERIAL PRIMARY KEY,
    department_name VARCHAR(100) NOT NULL,
    clinic_id INTEGER NOT NULL,

    CONSTRAINT fk_department_clinic
        FOREIGN KEY (clinic_id)
        REFERENCES clinic(clinic_id)
);

-- Doctor
CREATE TABLE doctor (
    doctor_id SERIAL PRIMARY KEY,
    doctor_name VARCHAR(100) NOT NULL,
    department_id INTEGER NOT NULL,

    CONSTRAINT fk_doctor_department
        FOREIGN KEY (department_id)
        REFERENCES department(department_id)
);

-- Patient
CREATE TABLE patient (
    patient_id SERIAL PRIMARY KEY,
    patient_name VARCHAR(100) NOT NULL,
    date_of_birth DATE NOT NULL,
    clinic_id INTEGER NOT NULL,
    doctor_id INTEGER NOT NULL,

    CONSTRAINT fk_patient_clinic
        FOREIGN KEY (clinic_id)
        REFERENCES clinic(clinic_id),

    CONSTRAINT fk_patient_doctor
        FOREIGN KEY (doctor_id)
        REFERENCES doctor(doctor_id)
);

-- Appointment
CREATE TABLE appointment (
    appointment_id SERIAL PRIMARY KEY,
    appointment_date DATE NOT NULL,
    appointment_time TIME NOT NULL,
    doctor_id INTEGER NOT NULL,
    patient_id INTEGER NOT NULL,

    CONSTRAINT fk_appointment_doctor
        FOREIGN KEY (doctor_id)
        REFERENCES doctor(doctor_id),

    CONSTRAINT fk_appointment_patient
        FOREIGN KEY (patient_id)
        REFERENCES patient(patient_id)
);

-- Observation
CREATE TABLE observation (
    observation_id SERIAL PRIMARY KEY,
    observation_text TEXT NOT NULL,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    appointment_id INTEGER NOT NULL,

    CONSTRAINT fk_observation_appointment
        FOREIGN KEY (appointment_id)
        REFERENCES appointment(appointment_id)
);

-- Diagnosis
CREATE TABLE diagnosis (
    diagnosis_id SERIAL PRIMARY KEY,
    diagnosis_text TEXT NOT NULL,
    observation_id INTEGER NOT NULL,

    CONSTRAINT fk_diagnosis_observation
        FOREIGN KEY (observation_id)
        REFERENCES observation(observation_id)
);

-- Attachment
CREATE TABLE attachment (
    attachment_id SERIAL PRIMARY KEY,
    attachment_name VARCHAR(255) NOT NULL,
    attachment_path VARCHAR(500) NOT NULL,
    attachment_type VARCHAR(100),
    observation_id INTEGER NOT NULL,

    CONSTRAINT fk_attachment_observation
        FOREIGN KEY (observation_id)
        REFERENCES observation(observation_id)
);