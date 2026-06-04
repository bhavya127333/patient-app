/**
 * Google Apps Script Webhook for MediIntake App Syncing
 * 
 * Instructions:
 * 1. Open Google Sheets (create a new sheet or open an existing one).
 * 2. Click "Extensions" -> "Apps Script".
 * 3. Clear any existing code in Code.gs and paste this script.
 * 4. Click "Save" (floppy disk icon).
 * 5. Click "Deploy" -> "New deployment".
 * 6. Select type: "Web app".
 * 7. Set:
 *    - Description: MediIntake Sync Webhook
 *    - Execute as: Me (your email address)
 *    - Who has access: Anyone (this is required so the Python backend can POST without OAuth redirects)
 * 8. Click "Deploy". Authorize permissions if prompted.
 * 9. Copy the "Web app URL" and set it as GOOGLE_SHEETS_WEBHOOK_URL in config.py or your environment variables.
 */

function doPost(e) {
  try {
    var rawData = e.postData.contents;
    var data = JSON.parse(rawData);
    
    var sheetName = data.sheetName;
    var rowData = data.rowData;
    
    var ss = SpreadsheetApp.getActiveSpreadsheet();
    var sheet = ss.getSheetByName(sheetName);
    
    // Create sheet and headers if it doesn't exist yet
    if (!sheet) {
      sheet = ss.insertSheet(sheetName);
      if (sheetName === "Users") {
        sheet.appendRow(["Timestamp", "Name", "Email", "Role", "Department", "Experience Years", "Hospital", "Portfolio"]);
      } else if (sheetName === "Patients") {
        sheet.appendRow(["Timestamp", "Patient Name", "Email"]);
      } else if (sheetName === "Doctors") {
        sheet.appendRow(["Timestamp", "Doctor Name", "Email", "Department", "Experience Years", "Hospital", "Portfolio"]);
      } else if (sheetName === "Logins") {
        sheet.appendRow(["Timestamp", "Name", "Email", "Role", "Department", "Hospital"]);
      } else if (sheetName === "Intakes") {
        sheet.appendRow([
          "Timestamp", "Patient Name", "Patient Email", "Chief Complaint", "Symptoms",
          "Severity", "Prediction", "Confidence", "Risk Level", "Risk Score",
          "Recommended Doctor", "Consultation Fee", "Medicines", "Prevention",
          "Nearby Hospitals", "AI Summary"
        ]);
      }
    }
    
    sheet.appendRow(rowData);
    
    return ContentService.createTextOutput(JSON.stringify({ success: true, message: "Row added successfully" }))
                         .setMimeType(ContentService.MimeType.JSON);
  } catch (error) {
    return ContentService.createTextOutput(JSON.stringify({ success: false, error: error.toString() }))
                         .setMimeType(ContentService.MimeType.JSON);
  }
}
