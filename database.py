import sqlite3
import os
from datetime import datetime

DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "patient_app.db")

def get_db_connection():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    """Initialize the SQLite database and create tables if they do not exist."""
    conn = get_db_connection()
    cursor = conn.cursor()
    
    # ── Users Table ───────────────────────────────────────────────────────────
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            email TEXT UNIQUE NOT NULL,
            password TEXT NOT NULL,
            role TEXT NOT NULL,
            department TEXT DEFAULT '',
            experience_years INTEGER DEFAULT 0,
            hospital TEXT DEFAULT '',
            portfolio TEXT DEFAULT ''
        )
    """)

    cursor.execute("PRAGMA table_info(users)")
    existing_user_columns = {row[1] for row in cursor.fetchall()}
    user_migrations = {
        "department": "TEXT DEFAULT ''",
        "experience_years": "INTEGER DEFAULT 0",
        "hospital": "TEXT DEFAULT ''",
        "portfolio": "TEXT DEFAULT ''"
    }
    for column, definition in user_migrations.items():
        if column not in existing_user_columns:
            cursor.execute(f"ALTER TABLE users ADD COLUMN {column} {definition}")
    
    # ── Intakes Table ─────────────────────────────────────────────────────────
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS intakes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            patient_id INTEGER,
            patient_name TEXT NOT NULL,
            patient_email TEXT NOT NULL,
            chief_complaint TEXT NOT NULL,
            symptoms TEXT NOT NULL,
            severity TEXT NOT NULL,
            prediction TEXT NOT NULL,
            confidence REAL NOT NULL,
            risk_level TEXT DEFAULT '',
            risk_score REAL DEFAULT 0,
            recommended_doctor TEXT DEFAULT '',
            consultation_fee TEXT DEFAULT '',
            medicines TEXT DEFAULT '',
            prevention TEXT DEFAULT '',
            nearby_hospitals TEXT DEFAULT '',
            consultation_status TEXT DEFAULT 'pending',
            summary TEXT NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (patient_id) REFERENCES users (id)
        )
    """)

    cursor.execute("PRAGMA table_info(intakes)")
    existing_columns = {row[1] for row in cursor.fetchall()}
    intake_migrations = {
        "risk_level": "TEXT DEFAULT ''",
        "risk_score": "REAL DEFAULT 0",
        "recommended_doctor": "TEXT DEFAULT ''",
        "consultation_fee": "TEXT DEFAULT ''",
        "medicines": "TEXT DEFAULT ''",
        "prevention": "TEXT DEFAULT ''",
        "nearby_hospitals": "TEXT DEFAULT ''",
        "consultation_status": "TEXT DEFAULT 'pending'"
    }
    for column, definition in intake_migrations.items():
        if column not in existing_columns:
            cursor.execute(f"ALTER TABLE intakes ADD COLUMN {column} {definition}")
    
    conn.commit()
    conn.close()
    print("[INFO] SQLite database initialized successfully at:", DB_PATH)

def register_user_db(name, email, password, role="patient", department="", experience_years=0, hospital="", portfolio=""):
    """Register a new user in the database."""
    email_clean = email.strip().lower()
    name_clean = name.strip()
    
    if not name_clean or not email_clean or not password:
        return False, "All fields are required."
        
    conn = get_db_connection()
    cursor = conn.cursor()
    
    try:
        cursor.execute(
            """
            INSERT INTO users (name, email, password, role, department, experience_years, hospital, portfolio)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (name_clean, email_clean, password, role, department.strip(), int(experience_years or 0), hospital.strip(), portfolio.strip())
        )
        conn.commit()
        return True, "Registration successful!"
    except sqlite3.IntegrityError:
        return False, "Email already registered."
    finally:
        conn.close()

def check_login_db(email, password):
    """Authenticate a user and return their details if successful."""
    email_clean = email.strip().lower()
    
    conn = get_db_connection()
    cursor = conn.cursor()
    
    cursor.execute(
        """
        SELECT id, name, email, password, role, department, experience_years, hospital, portfolio
        FROM users WHERE email = ?
        """,
        (email_clean,)
    )
    user_row = cursor.fetchone()
    conn.close()
    
    if user_row and user_row["password"] == password:
        return {
            "id": user_row["id"],
            "name": user_row["name"],
            "email": user_row["email"],
            "role": user_row["role"],
            "department": user_row["department"],
            "experience_years": user_row["experience_years"],
            "hospital": user_row["hospital"],
            "portfolio": user_row["portfolio"]
        }
    return None

def save_intake_db(
    patient_name,
    patient_email,
    chief_complaint,
    symptoms,
    severity,
    prediction,
    confidence,
    summary,
    risk_level="",
    risk_score=0,
    recommended_doctor="",
    consultation_fee="",
    medicines="",
    prevention="",
    nearby_hospitals=""
):
    """Save a patient symptom intake and AI summary report to the database."""
    conn = get_db_connection()
    cursor = conn.cursor()
    
    # Try to find user ID by email
    cursor.execute("SELECT id FROM users WHERE email = ?", (patient_email.strip().lower(),))
    user_row = cursor.fetchone()
    patient_id = user_row["id"] if user_row else None
    
    try:
        cursor.execute("""
            INSERT INTO intakes (
                patient_id, patient_name, patient_email, chief_complaint, symptoms,
                severity, prediction, confidence, risk_level, risk_score,
                recommended_doctor, consultation_fee, medicines, prevention,
                nearby_hospitals, consultation_status, summary
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            patient_id,
            patient_name.strip(),
            patient_email.strip().lower(),
            chief_complaint.strip(),
            symptoms.strip(),
            severity.strip().lower(),
            prediction.strip(),
            float(confidence),
            risk_level.strip(),
            float(risk_score or 0),
            recommended_doctor.strip(),
            consultation_fee.strip(),
            medicines.strip(),
            prevention.strip(),
            nearby_hospitals.strip(),
            "pending",
            summary.strip()
        ))
        conn.commit()
        return True
    except Exception as e:
        print("[ERROR] Error saving intake to database:", e)
        return False
    finally:
        conn.close()

def get_all_intakes():
    """Fetch all patient intake reports, formatted for UI rendering."""
    conn = get_db_connection()
    cursor = conn.cursor()
    
    cursor.execute("""
        SELECT id, patient_name, patient_email, chief_complaint, symptoms, severity,
               prediction, confidence, risk_level, risk_score, recommended_doctor,
               consultation_fee, medicines, prevention, nearby_hospitals,
               consultation_status, summary, created_at
        FROM intakes
        ORDER BY created_at DESC
    """)
    rows = cursor.fetchall()
    conn.close()
    
    intakes = []
    for r in rows:
        # Format date time for display (e.g. 09:14 AM or 27 May)
        dt = datetime.strptime(r["created_at"], "%Y-%m-%d %H:%M:%S")
        time_str = dt.strftime("%I:%M %p")
        
        intakes.append({
            "id": r["id"],
            "name": r["patient_name"],
            "email": r["patient_email"],
            "complaint": r["chief_complaint"],
            "symptoms": r["symptoms"],
            "severity": r["severity"],
            "prediction": r["prediction"],
            "confidence": r["confidence"],
            "risk_level": r["risk_level"] or "Unreviewed",
            "risk_score": r["risk_score"] or 0,
            "recommended_doctor": r["recommended_doctor"] or "General Physician",
            "consultation_fee": r["consultation_fee"] or "Rs. 500-1000",
            "medicines": r["medicines"] or "Use medicines only as prescribed by a clinician.",
            "prevention": r["prevention"] or "Monitor symptoms and seek care if symptoms worsen.",
            "nearby_hospitals": r["nearby_hospitals"] or "Nearest emergency department if symptoms are severe.",
            "consultation_status": r["consultation_status"] or "pending",
            "time": time_str,
            "summary": r["summary"],
            "date": dt.strftime("%Y-%m-%d")
        })
    return intakes

def update_consultation_status(intake_id, status):
    allowed = {"pending", "accepted", "completed", "rejected"}
    if status not in allowed:
        return False
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("UPDATE intakes SET consultation_status = ? WHERE id = ?", (status, intake_id))
    conn.commit()
    changed = cursor.rowcount > 0
    conn.close()
    return changed

def get_doctors():
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("""
        SELECT id, name, email, department, experience_years, hospital, portfolio
        FROM users
        WHERE role = 'doctor'
        ORDER BY department, name
    """)
    rows = cursor.fetchall()
    conn.close()
    return [dict(row) for row in rows]

def get_database_snapshot():
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("""
        SELECT id, name, email, role, department, experience_years, hospital
        FROM users ORDER BY id DESC
    """)
    users = [dict(row) for row in cursor.fetchall()]
    cursor.execute("""
        SELECT id, patient_name, patient_email, chief_complaint, severity, prediction,
               confidence, risk_level, risk_score, recommended_doctor, consultation_status, created_at
        FROM intakes ORDER BY id DESC
    """)
    intakes = [dict(row) for row in cursor.fetchall()]
    conn.close()
    return {"users": users, "intakes": intakes}

def get_dashboard_stats():
    """Calculate dynamically updating statistics for the Doctor Dashboard."""
    conn = get_db_connection()
    cursor = conn.cursor()
    
    # Today count
    cursor.execute("""
        SELECT COUNT(*) FROM intakes 
        WHERE date(created_at, 'localtime') = date('now', 'localtime')
    """)
    today_count = cursor.fetchone()[0]
    
    # Critical cases count
    cursor.execute("""
        SELECT COUNT(*) FROM intakes 
        WHERE severity = 'critical' AND date(created_at, 'localtime') = date('now', 'localtime')
    """)
    critical_count = cursor.fetchone()[0]
    
    # Total count
    cursor.execute("SELECT COUNT(*) FROM intakes")
    total_count = cursor.fetchone()[0]

    cursor.execute("""
        SELECT COUNT(*) FROM intakes
        WHERE risk_level = 'High' AND date(created_at, 'localtime') = date('now', 'localtime')
    """)
    high_risk_count = cursor.fetchone()[0]
    
    conn.close()
    
    return {
        "today_count": today_count,
        "critical_count": critical_count,
        "total_count": total_count,
        "high_risk_count": high_risk_count
    }

# Run init_db on imports to make sure tables exist
init_db()
