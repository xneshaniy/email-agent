import sys
import os

sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from modules.sender import EmailSender
from config.settings import (
    SMTP_HOST, SMTP_PORT, SMTP_EMAIL, SMTP_PASSWORD, 
    SENDER_NAME, HTML_SIGNATURE
)

def send_test_email():
    print("Initiating test send to osmanraifq@gmail.com...")
    
    sender = EmailSender(
        smtp_host=SMTP_HOST,
        smtp_port=SMTP_PORT,
        email=SMTP_EMAIL,
        password=SMTP_PASSWORD,
        sender_name=SENDER_NAME,
        signature=HTML_SIGNATURE
    )

    if sender.connect():
        success = sender.send_email(
            to_email="osmanraifq@gmail.com",
            to_name="Osman Raifq",
            subject="Test Message - AI Email Outreach Agent",
            body="<p>Hello Osman,</p><p>This is a test message from the AI Email Outreach Agent. Please let us know if you received this successfully.</p>",
            tracking_id="test_msg_001"
        )
        sender.disconnect()
        
        if success:
            print("Done: Test email sent successfully to osmanraifq@gmail.com!")
        else:
            print("Error: Failed to send test email.")
    else:
        print("Error: SMTP connection failed. Check your config/settings.py and .env file.")

if __name__ == "__main__":
    send_test_email()
