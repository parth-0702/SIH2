import smtplib
from email.message import EmailMessage

API_KEY = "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"
SENDER = "navixa55@gmail.com"
RECIPIENT = "poza4706@gmail.com"

msg = EmailMessage()
msg["From"] = SENDER
msg["To"] = RECIPIENT
msg["Subject"] = "Netra-Screen account activation (Test)"
msg.set_content(f"Open this single-use link within 24 hours: netrascreen://patient/activation?token=test_token_123\nIf unexpected, contact your clinic.")

print(f"Connecting to smtp.sendgrid.net:587 as apikey...")
try:
    with smtplib.SMTP("smtp.sendgrid.net", 587, timeout=15) as smtp:
        smtp.starttls()
        smtp.login("apikey", API_KEY)
        smtp.send_message(msg)
    print("SUCCESS: Test email successfully sent to", RECIPIENT)
except Exception as e:
    print("FAILED:", type(e).__name__, e)
