import os

# ── Groq API Key ──────────────────────────────────────────────────────────────
# Set via environment variable: export GROQ_API_KEY="your_key_here"
# Or replace the default string below for quick local testing.
GROQ_API_KEY = os.environ.get(
    "GROQ_API_KEY",
    "YOUR_GROQ_API_KEY"
)

# ── Flask Secret Key ──────────────────────────────────────────────────────────
# Change this to a long random string in production.
SECRET_KEY = os.environ.get("FLASK_SECRET_KEY", "patient-intake-secret-2024")

# ── Google Sheets Syncing ─────────────────────────────────────────────────────
# Create a Google Web App via Apps Script and paste its URL below (Option 1).
GOOGLE_SHEETS_WEBHOOK_URL = os.environ.get("GOOGLE_SHEETS_WEBHOOK_URL", "")

# ── Google Sheets Direct Service Account Syncing (Option 2) ───────────────────
# Share your spreadsheet with the service account email found in google_credentials.json
# Paste the Spreadsheet ID from the sheet URL:
# e.g. https://docs.google.com/spreadsheets/d/SPREADSHEET_ID/edit
GOOGLE_SPREADSHEET_NAME = os.environ.get("GOOGLE_SPREADSHEET_NAME", "MediIntake Data")
GOOGLE_SPREADSHEET_ID = os.environ.get("GOOGLE_SPREADSHEET_ID", "17Z4q5Eaov0xVjAtfayEZNPqKskkiBQzTJWYI2HgwS0o")

# Google Maps Platform key for live location, nearby hospitals, and directions.
# Enable: Maps JavaScript API, Places API, Directions API.
GOOGLE_MAPS_API_KEY = os.environ.get("GOOGLE_MAPS_API_KEY", "")