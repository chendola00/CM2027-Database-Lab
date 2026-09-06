# CM2027 Database Lab 1

Healthcare database application developed for CM2027 Databases and Data Models.

## Technologies

- PostgreSQL
- Python
- Streamlit
- psycopg

## Project Structure

```text
Lab1/
├── database/
│   ├── schema.sql
│   └── seed.sql
├── db/
│   ├── connection.py
│   ├── clinic.py
│   ├── department.py
│   ├── doctor.py
│   ├── patient.py
│   ├── appointment.py
│   ├── observation.py
│   ├── diagnosis.py
│   └── attachment.py
├── pages/
│   ├── clinics.py
│   ├── doctors.py
│   ├── patients.py
│   └── appointments.py
├── uploads/
├── .env.example
├── .gitignore
├── app.py
├── requirements.txt
└── README.md
```

## How to setup

### 1. Clone the repository

```bash
git clone <repository-url>
cd CM2027-Database-Lab1
```

### 2. Create a virtual environment

```bash
python3 -m venv .venv
source .venv/bin/activate
```

### 3. Install dependencies

```bash
pip install -r requirements.txt
```

### 4. Create the PostgreSQL database

```bash
psql -U postgres
```

Then:

```sql
CREATE DATABASE healthcare_lab;
\q
```

### 5. Configure environment variables

Create a `.env` file based on `.env.example`:

```text
DB_NAME=healthcare_lab
DB_USER=postgres
DB_PASSWORD=your_postgresql_password
DB_HOST=localhost
DB_PORT=5432
```

### 6. Create the database tables

```bash
psql -U postgres -d healthcare_lab -f database/schema.sql
```

### 7. Insert test data

```bash
psql -U postgres -d healthcare_lab -f database/seed.sql
```

### 8. Run the application

```bash
python -m streamlit run app.py
```

Open:

```text
http://localhost:8501
```