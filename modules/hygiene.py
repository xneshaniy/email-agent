"""
Email Hygiene Module
Validates email syntax and verifies MX records to reduce bounce rates.
"""

import re
import dns.resolver
from rich.console import Console

console = Console()

def is_valid_syntax(email: str) -> bool:
    """Check if the email address follows a valid syntax."""
    # Simple but effective regex for email validation
    pattern = r'^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$'
    return re.match(pattern, email) is not None

def has_mx_record(domain: str) -> bool:
    """Check if the domain has valid MX records."""
    try:
        answers = dns.resolver.resolve(domain, 'MX')
        return len(answers) > 0
    except (dns.resolver.NoAnswer, dns.resolver.NXDOMAIN, dns.resolver.Timeout, Exception):
        return False

def validate_email(email: str) -> tuple[bool, str]:
    """
    Perform full validation (syntax + MX).
    Returns (is_valid, error_message).
    """
    email = email.strip()
    if not email:
        return False, "Email is empty"

    if not is_valid_syntax(email):
        return False, f"Invalid syntax: {email}"

    domain = email.split('@')[-1]
    if not has_mx_record(domain):
        return False, f"No MX records found for domain: {domain}"

    return True, ""
