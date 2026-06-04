from flask import Flask, render_template, request, jsonify, session, redirect, url_for
import requests
import json
import pickle
import numpy as np
import threading
from datetime import datetime
from config import GROQ_API_KEY, SECRET_KEY, GOOGLE_SHEETS_WEBHOOK_URL, GOOGLE_SPREADSHEET_ID, GOOGLE_MAPS_API_KEY
from database import (
    register_user_db, check_login_db, save_intake_db, get_all_intakes,
    get_dashboard_stats, update_consultation_status, get_doctors, get_database_snapshot
)

app = Flask(__name__)
app.secret_key = SECRET_KEY

def sync_to_sheets_api(sheet_name: str, row_data: list):
    """Sync row to Google Sheets (Supports both Option 1 Webhook and Option 2 gspread Service Account)."""
    import os
    credentials_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "google_credentials.json")
    
    # ── Option 2: Direct Service Account Sync (via Spreadsheet ID, no Drive API needed) ──
    if os.path.exists(credentials_path) and GOOGLE_SPREADSHEET_ID:
        def target_gspread():
            try:
                import gspread
                from google.oauth2.service_account import Credentials

                # Only request Sheets scope — no Drive API required
                SCOPES = ['https://www.googleapis.com/auth/spreadsheets']
                creds = Credentials.from_service_account_file(credentials_path, scopes=SCOPES)
                client = gspread.authorize(creds)

                if not GOOGLE_SPREADSHEET_ID:
                    print("[WARNING] GOOGLE_SPREADSHEET_ID not set in config.py. Cannot sync to Google Sheets.")
                    return

                # Open by ID — does NOT require Google Drive API
                sheet = client.open_by_key(GOOGLE_SPREADSHEET_ID)

                try:
                    worksheet = sheet.worksheet(sheet_name)
                except gspread.exceptions.WorksheetNotFound:
                    worksheet = sheet.add_worksheet(title=sheet_name, rows="1000", cols="20")
                    if sheet_name == "Users":
                        worksheet.append_row(["Timestamp", "Name", "Email", "Role", "Department", "Experience Years", "Hospital", "Portfolio"])
                    elif sheet_name == "Patients":
                        worksheet.append_row(["Timestamp", "Patient Name", "Email"])
                    elif sheet_name == "Doctors":
                        worksheet.append_row(["Timestamp", "Doctor Name", "Email", "Department", "Experience Years", "Hospital", "Portfolio"])
                    elif sheet_name == "Logins":
                        worksheet.append_row(["Timestamp", "Name", "Email", "Role", "Department", "Hospital"])
                    elif sheet_name == "Intakes":
                        worksheet.append_row(["Timestamp", "Patient Name", "Patient Email",
                                              "Chief Complaint", "Symptoms", "Severity",
                                              "Prediction", "Confidence", "Risk Level",
                                              "Risk Score", "Recommended Doctor", "Consultation Fee",
                                              "Medicines", "Prevention", "Nearby Hospitals", "AI Summary"])

                worksheet.append_row([str(v) for v in row_data])
                print(f"[INFO] Synced {sheet_name} row to Google Sheets via Service Account (ID: {GOOGLE_SPREADSHEET_ID[:12]}...)")
            except Exception as e:
                print(f"[ERROR] gspread sync failed: {e}")

        threading.Thread(target=target_gspread, daemon=True).start()
        return

    # ── Option 1: Webhook URL Fallback ────────────────────────────────────
    if not GOOGLE_SHEETS_WEBHOOK_URL:
        return
        
    def target_webhook():
        try:
            payload = {
                "sheetName": sheet_name,
                "rowData": row_data
            }
            headers = {"Content-Type": "application/json"}
            resp = requests.post(GOOGLE_SHEETS_WEBHOOK_URL, json=payload, headers=headers, timeout=10)
            if resp.status_code == 200:
                print(f"[INFO] Successfully synced {sheet_name} row to Google Sheets via Webhook.")
            else:
                print(f"[WARNING] Google Sheets webhook returned status {resp.status_code}")
        except Exception as e:
            print(f"[ERROR] Failed to sync to Google Sheets via Webhook: {e}")
            
    threading.Thread(target=target_webhook, daemon=True).start()

# ── Symptom feature list matching the XGBoost model ──────────────────────────
SYMPTOMS = [
    "fever", "cough", "fatigue", "headache", "nausea", "vomiting",
    "chest_pain", "shortness_of_breath", "sore_throat", "runny_nose",
    "diarrhea", "abdominal_pain", "rash", "dizziness", "joint_pain",
    "muscle_pain", "back_pain", "chills", "sweating", "loss_of_appetite"
]

DISEASES = [
    "Common Cold", "Influenza", "COVID-19", "Pneumonia",
    "Gastroenteritis", "Dengue Fever", "Migraine", "Hypertension",
    "Diabetes Complication", "Allergic Reaction"
]

HOSPITALS = [
    {
        "name": "CityCare Multispeciality Hospital",
        "area": "Central City",
        "phone": "+91 98765 43210",
        "distance_km": 2.1,
        "services": ["Emergency", "General Medicine", "Diagnostics"]
    },
    {
        "name": "Metro Heart & Chest Centre",
        "area": "Ring Road",
        "phone": "+91 98765 43211",
        "distance_km": 3.4,
        "services": ["Cardiology", "Pulmonology", "ICU"]
    },
    {
        "name": "Sunrise Family Clinic",
        "area": "Market Street",
        "phone": "+91 98765 43212",
        "distance_km": 1.2,
        "services": ["Family Physician", "Vaccination", "Follow-up Care"]
    },
    {
        "name": "Apex Diagnostics & Day Care",
        "area": "Lake View",
        "phone": "+91 98765 43213",
        "distance_km": 4.0,
        "services": ["Lab Tests", "Imaging", "Day Care"]
    }
]

DISEASE_GUIDANCE = {
    "Common Cold": {
        "doctor": "General Physician / ENT Specialist",
        "consultation_fee": "Rs. 400-800",
        "medicines": ["Saline nasal spray", "Paracetamol for fever", "Antihistamine if advised"],
        "prevention": ["Wash hands often", "Avoid close contact while symptomatic", "Wear a mask in crowded places"],
        "hospital_services": ["General Medicine", "ENT", "Diagnostics"]
    },
    "Influenza": {
        "doctor": "General Physician",
        "consultation_fee": "Rs. 500-1000",
        "medicines": ["Paracetamol", "ORS/fluids", "Antiviral only if prescribed early"],
        "prevention": ["Annual flu vaccination", "Rest at home during fever", "Cover coughs and sneezes"],
        "hospital_services": ["General Medicine", "Diagnostics"]
    },
    "COVID-19": {
        "doctor": "General Physician / Pulmonologist",
        "consultation_fee": "Rs. 600-1200",
        "medicines": ["Paracetamol", "ORS/fluids", "Cough medicine only if prescribed"],
        "prevention": ["Mask if symptomatic", "Improve ventilation", "Test and isolate as clinically advised"],
        "hospital_services": ["Pulmonology", "Diagnostics", "Emergency"]
    },
    "Pneumonia": {
        "doctor": "Pulmonologist / General Physician",
        "consultation_fee": "Rs. 800-1500",
        "medicines": ["Antibiotics only after medical review", "Paracetamol", "Oxygen support if prescribed"],
        "prevention": ["Pneumococcal/flu vaccination if eligible", "Avoid smoking", "Seek care early for breathing difficulty"],
        "hospital_services": ["Pulmonology", "Emergency", "ICU"]
    },
    "Gastroenteritis": {
        "doctor": "Gastroenterologist / General Physician",
        "consultation_fee": "Rs. 600-1200",
        "medicines": ["ORS", "Zinc if advised", "Antiemetic/probiotic only if prescribed"],
        "prevention": ["Drink safe water", "Eat freshly prepared food", "Wash hands before meals"],
        "hospital_services": ["General Medicine", "Lab Tests", "Day Care"]
    },
    "Dengue Fever": {
        "doctor": "General Physician / Infectious Disease Specialist",
        "consultation_fee": "Rs. 700-1500",
        "medicines": ["Paracetamol only for fever", "ORS/fluids", "Avoid aspirin/ibuprofen unless doctor approves"],
        "prevention": ["Remove stagnant water", "Use mosquito repellent", "Use window screens or nets"],
        "hospital_services": ["Diagnostics", "Emergency", "Day Care"]
    },
    "Migraine": {
        "doctor": "Neurologist",
        "consultation_fee": "Rs. 900-1800",
        "medicines": ["Paracetamol if suitable", "NSAID/triptan only if prescribed", "Anti-nausea medicine if advised"],
        "prevention": ["Sleep regularly", "Track triggers", "Hydrate and avoid skipped meals"],
        "hospital_services": ["Neurology", "Diagnostics"]
    },
    "Hypertension": {
        "doctor": "Cardiologist / General Physician",
        "consultation_fee": "Rs. 800-1800",
        "medicines": ["BP medicines only as prescribed", "Do not skip existing BP medicine", "Avoid self-medicating for chest pain"],
        "prevention": ["Reduce salt", "Check BP regularly", "Exercise as medically safe"],
        "hospital_services": ["Cardiology", "Emergency", "Diagnostics"]
    },
    "Diabetes Complication": {
        "doctor": "Endocrinologist / Diabetologist",
        "consultation_fee": "Rs. 900-2000",
        "medicines": ["Continue prescribed diabetes medicines", "Glucose correction only by doctor plan", "ORS/fluids if dehydrated"],
        "prevention": ["Monitor blood sugar", "Foot care", "Regular HbA1c and kidney checks"],
        "hospital_services": ["General Medicine", "Lab Tests", "Day Care"]
    },
    "Allergic Reaction": {
        "doctor": "Allergist / Dermatologist / Emergency Physician",
        "consultation_fee": "Rs. 700-1600",
        "medicines": ["Antihistamine if previously safe", "Topical soothing lotion", "Emergency epinephrine only if prescribed"],
        "prevention": ["Avoid known triggers", "Read medicine/food labels", "Carry allergy card if severe"],
        "hospital_services": ["Emergency", "Dermatology", "General Medicine"]
    }
}

CRITICAL_KEYWORDS = [
    "chest pain", "shortness of breath", "difficulty breathing", "unconscious",
    "stroke", "seizure", "blue lips", "severe bleeding", "confusion"
]

# ── Load XGBoost model ────────────────────────────────────────────────────────
try:
    with open("disease_model.pkl", "rb") as f:
        model = pickle.load(f)
except FileNotFoundError:
    model = None
    print("[WARNING] disease_model.pkl not found. Run train_model.py first.")


def symptoms_to_vector(symptom_text: str) -> np.ndarray:
    """Convert free-text symptom string into a binary feature vector."""
    text_lower = symptom_text.lower()
    return np.array([1 if s.replace("_", " ") in text_lower or s in text_lower
                     else 0 for s in SYMPTOMS], dtype=float).reshape(1, -1)


def predict_disease(symptom_text: str):
    """Return a list of (disease, probability) sorted by probability desc."""
    if model is None:
        # Deterministic mock when model is not trained yet
        vec = symptoms_to_vector(symptom_text)
        raw = (np.abs(np.random.RandomState(42).randn(len(DISEASES))) *
               vec.sum() / len(SYMPTOMS))
        raw = raw / (raw.sum() + 1e-9)
        return sorted(zip(DISEASES, raw.tolist()), key=lambda x: x[1], reverse=True)

    vec = symptoms_to_vector(symptom_text)
    proba = model.predict_proba(vec)[0]
    # model.classes_ maps indices → disease names
    return sorted(
        [(DISEASES[int(c)] if int(c) < len(DISEASES) else f"Disease-{c}", float(p))
         for c, p in zip(model.classes_, proba)],
        key=lambda x: x[1], reverse=True
    )


def get_nearby_hospitals(disease_name: str, limit: int = 3):
    """Return nearby care options matching the predicted condition."""
    guidance = DISEASE_GUIDANCE.get(disease_name, {})
    services = set(guidance.get("hospital_services", []))

    def score(hospital):
        service_match = len(services.intersection(hospital["services"]))
        return (-service_match, hospital["distance_km"])

    return sorted(HOSPITALS, key=score)[:limit]


def build_risk_analysis(symptom_text: str, severity: str, top_probability: float):
    """Create a lightweight risk analysis for triage and admin review."""
    text = symptom_text.lower()
    keyword_hits = [keyword for keyword in CRITICAL_KEYWORDS if keyword in text]
    severity_lower = (severity or "mild").lower()
    probability = float(top_probability or 0)

    risk_score = min(100, round(
        probability * 0.55
        + (30 if severity_lower == "critical" else 15 if severity_lower == "moderate" else 5)
        + min(len(keyword_hits) * 12, 30),
        1
    ))

    if severity_lower == "critical" or keyword_hits or risk_score >= 75:
        level = "High"
        triage = "Seek urgent medical care or emergency services now."
    elif severity_lower == "moderate" or risk_score >= 45:
        level = "Medium"
        triage = "Book a same-day or next-day consultation and monitor symptoms closely."
    else:
        level = "Low"
        triage = "Routine consultation is usually appropriate if symptoms remain mild."

    return {
        "level": level,
        "score": risk_score,
        "triage": triage,
        "red_flags": keyword_hits,
        "disclaimer": "Preliminary AI triage only. A licensed clinician must confirm diagnosis and treatment."
    }


def enrich_prediction(disease_name: str, probability: float, symptom_text: str, severity: str = "mild"):
    """Attach doctor, fee, medicine, prevention, hospital, and risk guidance."""
    guidance = DISEASE_GUIDANCE.get(disease_name, {
        "doctor": "General Physician",
        "consultation_fee": "Rs. 500-1000",
        "medicines": ["Use only medicines prescribed by a clinician"],
        "prevention": ["Monitor symptoms", "Stay hydrated", "Seek care if symptoms worsen"],
        "hospital_services": ["General Medicine"]
    })
    return {
        "disease": disease_name,
        "probability": round(float(probability) * 100, 1),
        "doctor": guidance["doctor"],
        "consultation_fee": guidance["consultation_fee"],
        "medicines": guidance["medicines"],
        "prevention": guidance["prevention"],
        "nearby_hospitals": get_nearby_hospitals(disease_name),
        "risk": build_risk_analysis(symptom_text, severity, float(probability) * 100)
    }


# ── Routes ────────────────────────────────────────────────────────────────────

@app.route("/")
def landing():
    user = session.get("user")
    return render_template("landing.html", user=user)


@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        data = request.get_json()
        email = data.get("email", "").strip().lower()
        name = data.get("name", "").strip()
        password = data.get("password", "")
        role = data.get("role", "patient")
        department = data.get("department", "")
        experience_years = data.get("experience_years", 0)
        hospital = data.get("hospital", "")
        portfolio = data.get("portfolio", "")

        success, message = register_user_db(name, email, password, role, department, experience_years, hospital, portfolio)
        if success:
            # Sync to Google Sheets!
            timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            sync_to_sheets_api("Users", [timestamp, name, email, role, department, experience_years, hospital, portfolio])
            if role == "doctor":
                sync_to_sheets_api("Doctors", [timestamp, name, email, department, experience_years, hospital, portfolio])
            else:
                sync_to_sheets_api("Patients", [timestamp, name, email])

        return jsonify({"success": success, "message": message})
    return render_template("register.html")


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        data = request.get_json()
        email = data.get("email", "").strip().lower()
        password = data.get("password", "")

        user = check_login_db(email, password)
        if not user:
            return jsonify({"success": False, "message": "Invalid email or password."})

        session["user"] = {
            "email": user["email"], "name": user["name"], "role": user["role"],
            "department": user.get("department", ""), "experience_years": user.get("experience_years", 0),
            "hospital": user.get("hospital", ""), "portfolio": user.get("portfolio", "")
        }
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        sync_to_sheets_api("Logins", [
            timestamp,
            user["name"],
            user["email"],
            user["role"],
            user.get("department", ""),
            user.get("hospital", "")
        ])
        return jsonify({"success": True, "role": user["role"]})
    return render_template("login.html")


@app.route("/logout")
def logout():
    session.pop("user", None)
    return redirect(url_for("landing"))


@app.route("/dashboard")
def dashboard():
    user = session.get("user")
    if not user or user["role"] != "doctor":
        return redirect(url_for("login"))
    
    intakes = get_all_intakes()
    stats = get_dashboard_stats()
    return render_template("doctor_dashboard.html", user=user, intakes=intakes, stats=stats)


@app.route("/doctors")
def doctors():
    return render_template("doctor_directory.html", doctors=get_doctors(), user=session.get("user"))


@app.route("/admin/database")
def admin_database():
    user = session.get("user")
    if not user or user["role"] != "doctor":
        return redirect(url_for("login"))
    return render_template("database_view.html", data=get_database_snapshot(), user=user)


@app.route("/consultation/<int:intake_id>/status", methods=["POST"])
def consultation_status(intake_id):
    user = session.get("user")
    if not user or user["role"] != "doctor":
        return jsonify({"success": False, "message": "Doctor login required."}), 403
    status = (request.get_json() or {}).get("status", "pending")
    success = update_consultation_status(intake_id, status)
    return jsonify({"success": success, "status": status})


@app.route("/maps_config")
def maps_config():
    return jsonify({"api_key": GOOGLE_MAPS_API_KEY})


@app.route("/nearby_hospitals", methods=["POST"])
def nearby_hospitals():
    data = request.get_json() or {}
    disease = data.get("disease", "")
    lat = data.get("lat")
    lng = data.get("lng")
    fallback = get_nearby_hospitals(disease)

    if not GOOGLE_MAPS_API_KEY or lat is None or lng is None:
        return jsonify({"source": "fallback", "hospitals": fallback})

    try:
        resp = requests.get(
            "https://maps.googleapis.com/maps/api/place/nearbysearch/json",
            params={
                "location": f"{lat},{lng}",
                "radius": 8000,
                "type": "hospital",
                "keyword": disease or "hospital",
                "key": GOOGLE_MAPS_API_KEY
            },
            timeout=10
        )
        resp.raise_for_status()
        results = resp.json().get("results", [])[:6]
        hospitals = []
        for place in results:
            loc = place.get("geometry", {}).get("location", {})
            dest_lat, dest_lng = loc.get("lat"), loc.get("lng")
            directions_url = ""
            if dest_lat and dest_lng:
                directions_url = f"https://www.google.com/maps/dir/?api=1&origin={lat},{lng}&destination={dest_lat},{dest_lng}&travelmode=driving"
            hospitals.append({
                "name": place.get("name", "Hospital"),
                "area": place.get("vicinity", "Nearby"),
                "distance_km": "",
                "phone": "Open in Maps for contact",
                "rating": place.get("rating", ""),
                "directions_url": directions_url,
                "services": ["Hospital", "Emergency"]
            })
        return jsonify({"source": "google", "hospitals": hospitals or fallback})
    except Exception as e:
        print("[ERROR] Google Places lookup failed:", e)
        return jsonify({"source": "fallback", "hospitals": fallback})


# ── Groq Chat Endpoint ────────────────────────────────────────────────────────

GROQ_SYSTEM_PROMPT = """You are MediIntake — an empathetic, professional AI medical intake assistant.

Your workflow:
1. Greet the patient warmly and ask for their chief complaint.
2. Ask ONE focused follow-up question at a time: onset, duration, severity (1–10), location, aggravating/relieving factors.
3. Capture: past medical history, chronic conditions, known allergies, current medications.
4. After gathering enough info, internally tag severity: Mild | Moderate | Critical.
5. When the patient says "done", "that's all", or "generate summary", output ONLY a structured Markdown summary using these exact headings:
   ### Chief Complaint
   ### Symptom Timeline
   ### Symptom Details
   ### Medical History
   ### Allergies & Medications
   ### Severity Assessment
   ### Recommended Next Steps

Rules:
- Never diagnose definitively; always say "possible" or "may indicate".
- Keep questions brief and compassionate.
- Never ask more than one question per message.
- If critical symptoms (chest pain, difficulty breathing, stroke signs) are reported, immediately recommend emergency care."""

GROQ_SYSTEM_PROMPT_DOCTOR = """You are MediIntake MD — a professional clinical assistant for healthcare providers. 
Your role is to help doctors analyze patient data, review intake summaries, provide clinical insights, or answer general medical questions.
Always maintain a professional, clinical, and precise tone. If requested, help summarize patient intake data or highlight risk indicators (such as high-severity classifications or critical symptoms)."""


@app.route("/chat", methods=["POST"])
def chat():
    data = request.get_json()
    messages = data.get("messages", [])
    chat_type = data.get("type", "patient")

    system_prompt = GROQ_SYSTEM_PROMPT_DOCTOR if chat_type == "doctor" else GROQ_SYSTEM_PROMPT

    payload = {
        "model": "llama-3.3-70b-versatile",
        "max_tokens": 1024,
        "messages": [{"role": "system", "content": system_prompt}] + messages
    }
    headers = {
        "Authorization": f"Bearer {GROQ_API_KEY}",
        "Content-Type": "application/json"
    }

    try:
        resp = requests.post(
            "https://api.groq.com/openai/v1/chat/completions",
            headers=headers, json=payload, timeout=30
        )
        resp.raise_for_status()
        result = resp.json()
        reply = result["choices"][0]["message"]["content"]
        return jsonify({"success": True, "reply": reply})
    except requests.exceptions.RequestException as e:
        return jsonify({"success": False, "reply": f"Connection error: {str(e)}"}), 500
    except (KeyError, IndexError) as e:
        return jsonify({"success": False, "reply": "Unexpected API response format."}), 500


# ── Disease Prediction Endpoint ───────────────────────────────────────────────

@app.route("/predict", methods=["POST"])
def predict():
    data = request.get_json()
    symptom_text = data.get("symptoms", "")
    severity = data.get("severity", "mild")
    predictions = predict_disease(symptom_text)
    return jsonify({
        "predictions": [
            enrich_prediction(disease_name=d, probability=p, symptom_text=symptom_text, severity=severity)
            for d, p in predictions[:6]
        ]
    })


# ── Submit Patient Intake Endpoint ───────────────────────────────────────────

@app.route("/submit_intake", methods=["POST"])
def submit_intake():
    user = session.get("user")
    # Allow logged-in patient or fallback to anonymous/guest details
    patient_name = user["name"] if user else "Anonymous Patient"
    patient_email = user["email"] if user else "anonymous@mediintake.com"
    
    data = request.get_json()
    chief_complaint = data.get("chief_complaint", "").strip()
    symptoms = data.get("symptoms", "").strip()
    severity = data.get("severity", "mild").strip()
    prediction = data.get("prediction", "Unknown").strip()
    confidence = data.get("confidence", 0.0)
    summary = data.get("summary", "").strip()
    guidance = enrich_prediction(
        disease_name=prediction,
        probability=float(confidence or 0) / 100,
        symptom_text=f"{chief_complaint}\n{symptoms}\n{summary}",
        severity=severity
    )
    medicines = "; ".join(guidance["medicines"])
    prevention = "; ".join(guidance["prevention"])
    nearby_hospitals = "; ".join(
        f"{h['name']} ({h['area']}, {h['distance_km']} km, {h['phone']})"
        for h in guidance["nearby_hospitals"]
    )
    risk_level = guidance["risk"]["level"]
    risk_score = guidance["risk"]["score"]
    recommended_doctor = guidance["doctor"]
    consultation_fee = guidance["consultation_fee"]
    
    if not chief_complaint or not summary:
        return jsonify({"success": False, "message": "Chief complaint and summary are required."}), 400
        
    success = save_intake_db(
        patient_name=patient_name,
        patient_email=patient_email,
        chief_complaint=chief_complaint,
        symptoms=symptoms,
        severity=severity,
        prediction=prediction,
        confidence=confidence,
        summary=summary,
        risk_level=risk_level,
        risk_score=risk_score,
        recommended_doctor=recommended_doctor,
        consultation_fee=consultation_fee,
        medicines=medicines,
        prevention=prevention,
        nearby_hospitals=nearby_hospitals
    )
    
    if success:
        # Sync to Google Sheets!
        # Row layout is admin-friendly for later verification and auditing.
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        sync_to_sheets_api("Intakes", [
            timestamp,
            patient_name,
            patient_email,
            chief_complaint,
            symptoms,
            severity,
            prediction,
            f"{confidence:.1f}%" if isinstance(confidence, (int, float)) else str(confidence),
            risk_level,
            risk_score,
            recommended_doctor,
            consultation_fee,
            medicines,
            prevention,
            nearby_hospitals,
            summary
        ])
        return jsonify({"success": True, "message": "Intake submitted successfully!", "guidance": guidance})
    return jsonify({"success": False, "message": "Error saving intake record."}), 500


if __name__ == "__main__":
    app.run(debug=True, port=5000)
