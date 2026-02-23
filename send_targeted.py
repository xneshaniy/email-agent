
import asyncio
import os
import json
from modules.sender import EmailSender
from modules.researcher import scrape_website, analyze_company
from modules.email_generator import generate_email_sequence
from modules.scheduler import Scheduler
from config.settings import (
    SMTP_HOST, SMTP_PORT, SMTP_EMAIL, SMTP_PASSWORD, 
    SENDER_NAME, OPENAI_API_KEY, HTML_SIGNATURE, validate
)

async def send_to_hammad():
    print("Initiating targeted send to Hammad ur Rehman...")
    validate()
    
    prospect = {
        "Person Name": "Hammad ur Rehman",
        "Email": "hammad.rehman@growthleder.com",
        "Company Name": "Growth Leder",
        "Website": "growthleder.com",
        "Industry": "Digital Agency",
        "Role": "CEO"
    }
    
    # 1. Research/Analysis
    print("Analyzing Growth Leder info...")
    website_data = scrape_website(prospect["Website"])
    analysis = analyze_company(prospect, website_data, OPENAI_API_KEY)
    
    # 2. Generate Refined Email (Senior Strategist Persona)
    print("Generating refined email...")
    email_sequence = generate_email_sequence(prospect, analysis, OPENAI_API_KEY)
    
    if not email_sequence or "initial" not in email_sequence:
        print("Error: Failed to generate email.")
        return

    # 3. Setup Scheduler & Sender
    scheduler = Scheduler()
    sender = EmailSender(
        smtp_host=SMTP_HOST,
        smtp_port=SMTP_PORT,
        email=SMTP_EMAIL,
        password=SMTP_PASSWORD,
        sender_name=SENDER_NAME,
        signature=HTML_SIGNATURE
    )

    # Get campaign ID (existing or new)
    campaign = scheduler.get_campaign_by_email(prospect["Email"])
    if campaign:
        campaign_id = campaign["id"]
        print(f"Existing campaign ID found: {campaign_id}")
    else:
        campaign_id = scheduler.add_campaign(
            email=prospect["Email"],
            person_name=prospect["Person Name"],
            company_name=prospect["Company Name"],
            website=prospect["Website"],
            industry=prospect["Industry"],
            sheet_row=2,
            email_sequence=email_sequence
        )
        print(f"Created new campaign ID: {campaign_id}")

    # 4. Send with Tracking Pixel
    tracking_id = f"{campaign_id}_1"
    print(f"Sending email with Tracking ID: {tracking_id}...")
    
    if sender.connect():
        success = sender.send_email(
            to_email=prospect["Email"],
            to_name=prospect["Person Name"],
            subject=email_sequence["initial"]["subject"],
            body=email_sequence["initial"]["body"],
            tracking_id=tracking_id
        )
        sender.disconnect()
        
        if success:
            scheduler.advance_stage(campaign_id, True, email_sequence["initial"]["subject"])
            print("Done: Email sent successfully!")
        else:
            print("Error: Failed to send email.")
    else:
        print("Error: SMTP connection failed.")

if __name__ == "__main__":
    asyncio.run(send_to_hammad())
