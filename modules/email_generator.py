"""
AI Email Generation Module
Uses OpenAI to create personalized cold email sequences.
"""

from openai import OpenAI
from rich.console import Console

console = Console()

NUM_FOLLOWUPS = 0  # Follow-ups disabled by user request


def predict_spam_score(body: str, client: OpenAI) -> float:
    """Predict the spam score (0-10) using OpenAI."""
    prompt = f"""Analyze the following email body for spam characteristics. 
Rate the spam risk on a scale of 0 to 10, where 0 is perfectly safe and 10 is definitely spam.
Consider factors like sales-y language, capitalization, excessive punctuation, and untrustworthy CTAs.

Email Body:
---
{body}
---

Output ONLY the numerical score.
"""
    try:
        response = client.chat.completions.create(
            model="gpt-4o-mini",
            messages=[{"role": "user", "content": prompt}],
            temperature=0,
        )
        score_text = response.choices[0].message.content.strip()
        return float(score_text)
    except Exception:
        return 0.0


def generate_email_sequence(
    prospect: dict,
    analysis: dict,
    api_key: str,
) -> dict:
    client = OpenAI(api_key=api_key)
    person_name = prospect.get("Person Name", "there")
    company_name = prospect.get("Company Name", "your company")
    industry = prospect.get("Industry", "your industry")
    
    prompt = f"""You are a professional B2B outreach specialist working for Growtheder.
Your task is to write a highly personalized cold email to a decision-maker based on the company information provided.

Company Name: {company_name}
Website Summary: {analysis.get('WHAT_THEY_DO', 'N/A')}
Industry: {industry}
Prospect Name: {person_name}
Prospect Role: {prospect.get('Prospect Role', 'Decision Maker')}
Prospect LinkedIn: {prospect.get('Linkedin', 'N/A')}

Our Company: Growtheder
Our Services:
- Accounting
- Bookkeeping
- Financial Accounting
- Tax Preparation
- Bank Reconciliation
- Lead Generation
- Virtual Assistance
- CV Sourcing
- General Research Services
- CRM Automation
- CRM Management

INSTRUCTIONS:
1. Reference something specific about the company or the individual from the Website Summary and LinkedIn.
2. Identify a possible pain point or growth opportunity based on their work.
3. Keep it concise (120–180 words).
4. Use a professional but natural tone. Adapt the tone: if they are an individual/influencer, be more personable; if a large B2B firm, remain highly professional.
5. End with a soft call-to-action (15-min call).
6. Avoid buzzwords and exaggerated claims.
7. Do not use emojis.
8. Write in plain text format.

STRUCTURE:
- Personalized opening
- Observed insight about their business
- Relevant service positioning
- Clear value proposition
- Soft CTA

=== OUTPUT FORMAT ===
Output ONLY the email body. No subject line. No explanations. No headers like ---INITIAL---. Just the body text starting with "Hi {person_name},".
"""

    try:
        response = client.chat.completions.create(
            model="gpt-4o-mini",
            messages=[{"role": "user", "content": prompt}],
            temperature=0.7,
        )
        body = response.choices[0].message.content.strip()
        
        # Predict spam score
        spam_score = predict_spam_score(body, client)
        
        # We still need a subject for the system to process it
        subject = f"Question about {company_name}'s back-office"
        
        return {
            "initial": {
                "subject": subject,
                "body": body,
                "spam_score": spam_score
            },
            "followups": []
        }

    except Exception as e:
        console.print(f"[red]X OpenAI generation failed: {e}[/red]")
        return _fallback_sequence(person_name, company_name, industry, analysis)


def _parse_email_sequence(text: str) -> dict:
    """Parse the AI-generated email sequence into structured format."""
    result = {"initial": None, "followups": []}

    sections = {}
    current_section = None
    current_lines = []

    for line in text.split("\n"):
        stripped = line.strip()

        if stripped.startswith("---INITIAL---"):
            if current_section:
                sections[current_section] = "\n".join(current_lines)
            current_section = "INITIAL"
            current_lines = []
            continue
        elif stripped.startswith("---FOLLOWUP_"):
            if current_section:
                sections[current_section] = "\n".join(current_lines)
            try:
                num = stripped.replace("---FOLLOWUP_", "").replace("---", "").strip()
                current_section = f"FOLLOWUP_{num}"
            except Exception:
                current_section = f"FOLLOWUP_{len(sections)}"
            current_lines = []
            continue

        if current_section:
            current_lines.append(line)

    if current_section:
        sections[current_section] = "\n".join(current_lines)

    for key, content in sections.items():
        subject = ""
        body_lines = []
        in_body = False

        for line in content.split("\n"):
            stripped = line.strip()
            if stripped.upper().startswith("SUBJECT:"):
                subject = stripped[len("SUBJECT:"):].strip()
            elif stripped.upper().startswith("BODY:"):
                in_body = True
                remaining = stripped[len("BODY:"):].strip()
                if remaining:
                    body_lines.append(remaining)
            elif in_body:
                body_lines.append(line)

        email_data = {
            "subject": subject,
            "body": "\n".join(body_lines).strip(),
        }

        if key == "INITIAL":
            result["initial"] = email_data
        else:
            result["followups"].append(email_data)

    if not result["initial"] or not result["initial"]["subject"]:
        raise ValueError("Failed to parse initial email from AI response")

    console.print(
        f"[green]OK[/green] Generated email sequence "
        f"(1 initial + {len(result['followups'])} follow-ups)"
    )
    return result


def _fallback_sequence(person_name: str, company_name: str, industry: str, analysis: dict) -> dict:
    """Generate a non-AI template as a safety net."""
    first_name = person_name.split()[0] if person_name != "there" else "there"
    service = analysis.get("RECOMMENDED_SERVICE", "growth strategy")
    gap = analysis.get("GROWTH_GAP_1", "untapped growth potential")
    opportunity = analysis.get("MEASURABLE_OPPORTUNITY", "significant growth")

    return {
        "initial": {
            "subject": f"Full-scale business support for {company_name}",
            "body": (
                f"Hi {first_name},\n\n"
                f"I've been looking into {company_name} and your work in {industry}. The way you handle {gap} is impressive, though it clearly requires significant operational oversight.\n\n"
                f"I'm Maria Smith from Growtheder. We partner with firms like yours to handle the back-office heavy lifting—specifically bookkeeping, tax preparation, and CRM automation. Our goal is to free up your senior team to focus on high-level advisory while we ensure the day-to-day stays seamless.\n\n"
                f"By offloading these operational tasks, we've helped similar teams gain back significant bandwidth every week. I'd love to see if our support model aligns with your current growth goals.\n\n"
                f"Do you have 15 minutes next week for a brief call to explore this further?\n\n"
                f"Best regards,\n"
                f"Maria Smith"
            ),
        },
        "followups": [],
    }
