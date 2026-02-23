"""
Growtheder AI Email Outreach Agent — Settings
Loads configuration from .env file and validates required credentials.
"""

import os
from pathlib import Path
from dotenv import load_dotenv

# Load .env from project root
PROJECT_ROOT = Path(__file__).resolve().parent.parent
load_dotenv(PROJECT_ROOT / ".env")


# ─── SMTP Settings ────────────────────────────────────────────
SMTP_HOST = os.getenv("SMTP_HOST", "smtp.stackmail.com")
SMTP_PORT = int(os.getenv("SMTP_PORT", "465"))
SMTP_EMAIL = os.getenv("SMTP_EMAIL", "sevrice@growthleder.com")
SMTP_PASSWORD = os.getenv("SMTP_PASSWORD", "")
SMTP_USE_SSL = os.getenv("SMTP_USE_SSL", "true").lower() == "true"
SENDER_NAME = "Maria Smith"

# ─── OpenAI AI ──────────────────────────────────────────────────
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "")
SEARCHAPI_API_KEY = os.getenv("SEARCHAPI_API_KEY", "")
OLLAMA_API_KEY = os.getenv("OLLAMA_API_KEY", "")
BASE_URL = os.getenv("BASE_URL", "http://localhost:8000")

# Dashboard Credentials
DASHBOARD_USERNAME = os.getenv("DASHBOARD_USERNAME", "admin")
DASHBOARD_PASSWORD = os.getenv("DASHBOARD_PASSWORD", "admin123")

# ─── Google Sheets ─────────────────────────────────────────────
GOOGLE_SHEET_ID = os.getenv("GOOGLE_SHEET_ID", "")
GOOGLE_CREDENTIALS_FILE = os.getenv(
    "GOOGLE_CREDENTIALS_FILE",
    str(PROJECT_ROOT / "config" / "credentials.json"),
)

# ─── Rate Limiting ─────────────────────────────────────────────
EMAILS_PER_HOUR = int(os.getenv("EMAILS_PER_HOUR", "20"))
DELAY_BETWEEN_EMAILS = int(os.getenv("DELAY_BETWEEN_EMAILS", "180"))  # seconds

# --- Follow-Up Schedule (days after initial email) -------------
FOLLOWUP_DAYS = []  # Follow-ups disabled by user request

# ─── Company Info ──────────────────────────────────────────────
COMPANY_NAME = "Growtheder"
COMPANY_TAGLINE = "Your back-office growth partner for accounting firms"
SERVICES = [
    "Bookkeeping Support",
    "Tax Preparation Assistance",
    "CRM Workflow Automation",
    "Lead Generation for Accounting Firms",
    "Operational Efficiency Consulting",
    "Virtual Assistance",
]

HTML_SIGNATURE = """
<table style="font-family: 'Segoe UI', Arial, sans-serif; max-width: 420px; color: #1f2933; width: 53.3673%;" border="0" cellspacing="0" cellpadding="0">
  <tbody>
    <tr>
      <td style="padding: 12px 14px 12px 0px; vertical-align: middle; width: 36.2768%;">
        <img style="display: block; border: none;" src="https://image2url.com/r2/default/images/1769962055675-5677ac46-040e-4005-8ac8-c5f518c3ec27.png" alt="Growth Leder" width="85">
      </td>
      <td style="padding: 12px 0px 12px 14px; border-left: 2px solid #1f2933; width: 63.7232%;">
        <div style="font-size: 16px; font-weight: 600; line-height: 1.3;">Maria Smith</div>
        <div style="font-size: 13px; font-weight: 500; margin-top: 2px;">Partnership Manager</div>
        <div style="font-size: 13px; font-weight: 500; margin-bottom: 8px;">Growth Leder</div>
        <div style="font-size: 13px; line-height: 1.6;">
          <span style="color: #3598db;"><a style="color: #3598db; text-decoration: none;" href="mailto:maria.smith@growthleder.com">maria.smith@growthleder.com</a></span><br>
          <span style="color: #3598db;"><a style="color: #3598db; text-decoration: none;" href="https://growthleder.com" target="_blank" rel="noopener">growthleder.com</a></span><br>
          <a style="color: #1f2933; text-decoration: none; font-weight: 600;" href="https://calendly.com/growthleder/new-meeting" target="_blank" rel="noopener">Book a meeting with me →&nbsp;</a>
        </div>
      </td>
    </tr>
  </tbody>
</table>
"""


def validate():
    """Check that all required credentials are set."""
    missing = []
    if not SMTP_PASSWORD:
        missing.append("SMTP_PASSWORD")
    if not OPENAI_API_KEY:
        missing.append("OPENAI_API_KEY")
    if not GOOGLE_SHEET_ID:
        missing.append("GOOGLE_SHEET_ID")
    if missing:
        raise EnvironmentError(
            f"Missing required environment variables: {', '.join(missing)}\n"
            f"Please set them in your .env file at: {PROJECT_ROOT / '.env'}"
        )
