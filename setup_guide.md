# Growtheder AI Email Outreach Agent — Live Usage Guide

## 🚀 How to Run the Agent

Now that the agent is fully configured with Maria Smith's template and professional signature, here is how you use it daily.

### Step 1: Add Prospects

Open `data/prospects.csv` and add the people you want to email.

- **Columns to fill:** `Person Name`, `Email`, `Company Name`, `Website`, `Industry`, `Other Notes`.
- **Note:** Leave the `Status`, `Follow-Up Stage`, and `Last Sent` columns empty. The agent will fill those automatically.

### Step 2: Run a Dry Run (Optional but Recommended)

Before sending real emails, see what the agent would do:

```powershell
py -3.12 main.py run --dry-run
```

### Step 3: Run Live

Send the emails to everyone new in your CSV:

```powershell
py -3.12 main.py run
```

*The agent will wait 3 minutes between emails to protect your email domain.*

### Step 4: Check Status

See your campaign summary and metrics:

```powershell
py -3.12 main.py status
```

---

## ⚡ New Phase 1 Features

### 🛡️ Enhanced Deliverability

The agent now performs **Hygiene Checks** before every send:

- **Syntax Validation**: Ensures the email format is correct.
- **MX Record Check**: Verifies the recipient domain can actually receive mail.
- **Bounce Handling**: Detects failed deliveries via IMAP (configured in `.env`).

### 🤖 AI Spam Scoring

Every generated email is analyzed by AI to predict its "spamminess" (Score 0-10). If a score is above 7, a warning will appear in the console during execution.

### 🧪 A/B Testing

The agent automatically alternates between **Variant A** and **Variant B** for every message. You can find baseline templates in the `templates/` folder.

---

## ⚙️ Current Configuration

- **Sender:** Maria Smith
- **AI Model:** OpenAI GPT-4o-mini
- **Follow-ups:** **DISABLED** (The agent only sends the initial email).
- **Signature:** Professional HTML table signature integrated.

---

## 🛠️ Troubleshooting

### "Insufficient Quota" Error

If you see an OpenAI quota error, you need to add credits to your [OpenAI Billing Dashboard](https://platform.openai.com/account/billing). The agent will use a **Professional Fallback Template** until credits are added, so emails will still be sent successfully!

### Changing the Template

If you want to change the email text, open `modules/email_generator.py` and update the `TEMPLATE_TO_USE` section.

### Switching back to Google Sheets

If you want to stop using the CSV and use a live Google Sheet:

1. Place your `credentials.json` in the `config/` folder.
2. Update `GOOGLE_SHEET_ID` in your `.env` file.
3. The agent will automatically detect and use the Sheet instead of the CSV.
