"""
SMTP Email Sender Module
Sends emails via Roundcube/StackMail SMTP server.
"""

import smtplib
import imaplib
import email
import re
import ssl
import time
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from email.utils import formataddr, parseaddr
from rich.console import Console
from modules.hygiene import validate_email

console = Console()


class EmailSender:
    """Handles SMTP connection and email sending."""

    def __init__(
        self,
        smtp_host: str,
        smtp_port: int,
        email: str,
        password: str,
        sender_name: str = "Growtheder BDO Team",
        use_ssl: bool = True,
        signature: str = "",
    ):
        self.smtp_host = smtp_host
        self.smtp_port = smtp_port
        self.email = email
        self.password = password
        self.sender_name = sender_name
        self.use_ssl = use_ssl
        self.signature = signature
        self.connection = None

    def connect(self):
        """Establish SMTP connection."""
        try:
            if self.use_ssl:
                context = ssl.create_default_context()
                self.connection = smtplib.SMTP_SSL(
                    self.smtp_host, self.smtp_port, context=context, timeout=30
                )
            else:
                self.connection = smtplib.SMTP(
                    self.smtp_host, self.smtp_port, timeout=30
                )
                self.connection.starttls()

            self.connection.login(self.email, self.password)
            console.print(
                f"[green]OK[/green] Connected to SMTP: {self.smtp_host}:{self.smtp_port}"
            )
            return True

        except smtplib.SMTPAuthenticationError as e:
            console.print(f"[red]X SMTP authentication failed: {e}[/red]")
            console.print(
                "[yellow]  Check your email and password in .env[/yellow]"
            )
            return False
        except Exception as e:
            console.print(f"[red]X SMTP connection failed: {e}[/red]")
            return False

    def disconnect(self):
        """Close SMTP connection."""
        if self.connection:
            try:
                self.connection.quit()
            except Exception:
                pass
            self.connection = None

    def send_email(
        self,
        to_email: str,
        to_name: str,
        subject: str,
        body: str,
        is_html: bool = False,
        tracking_id: str = None,
        max_retries: int = 3,
    ) -> tuple[bool, str]:
        """
        Send a single email.
        Returns (success, error_message).
        """
        last_error = ""
        for attempt in range(1, max_retries + 1):
            try:
                # Ensure connection is alive
                if not self.connection:
                    if not self.connect():
                        return False, "Failed to connect to SMTP server"

                # Validate email hygiene
                is_valid, validation_error = validate_email(to_email)
                if not is_valid:
                    console.print(f"[yellow]  Skipping {to_email}: {validation_error}[/yellow]")
                    return False, f"Hygiene check failed: {validation_error}"

                # Build the email message
                msg = MIMEMultipart("alternative")
                msg["From"] = formataddr((self.sender_name, self.email))
                msg["To"] = formataddr((to_name, to_email))
                msg["Subject"] = subject
                msg["Reply-To"] = self.email

                # Convert plain text to simple HTML for better formatting
                if not is_html:
                    html_body = body.replace("\n", "<br>\n")
                    html_body = f"""
<div style="font-family: Arial, Helvetica, sans-serif; font-size: 14px; color: #333; line-height: 1.6;">
{html_body}
</div>"""
                else:
                    html_body = body

                # Add signature if present
                if self.signature:
                    html_body += f"<br><br>{self.signature}"

                # Add tracking pixel
                if tracking_id:
                    from config.settings import BASE_URL
                    pixel_url = f"{BASE_URL}/t/{tracking_id}.png"
                    html_body += f'\n<img src="{pixel_url}" width="1" height="1" style="display:none !important;" />'

                # Attach both plain text and HTML versions
                msg.attach(MIMEText(body, "plain"))
                msg.attach(MIMEText(html_body, "html"))

                # Send
                self.connection.sendmail(self.email, to_email, msg.as_string())

                console.print(f"[green]OK[/green] Email sent to {to_name} <{to_email}>")
                return True, ""

            except smtplib.SMTPServerDisconnected:
                last_error = "SMTP Server Disconnected"
                console.print(f"[yellow]  {last_error}, reconnecting... (attempt {attempt}/{max_retries})[/yellow]")
                self.connection = None
                self.connect()
                time.sleep(2)

            except smtplib.SMTPRecipientsRefused as e:
                last_error = f"Recipient refused: {e}"
                console.print(f"[red]X {last_error}[/red]")
                return False, last_error

            except Exception as e:
                last_error = str(e)
                console.print(f"[red]X Send failed (attempt {attempt}/{max_retries}): {last_error}[/red]")
                if attempt < max_retries:
                    wait = 2 ** attempt
                    console.print(f"[yellow]  Retrying in {wait}s...[/yellow]")
                    time.sleep(wait)
                    self.connection = None
                    self.connect()

        console.print(f"[red]X All retries failed for {to_email}[/red]")
        return False, last_error

    def send_test(self, test_email: str = None) -> bool:
        """Send a test email to verify SMTP connection."""
        target = test_email or self.email
        return self.send_email(
            to_email=target,
            to_name="Test Recipient",
            subject="✅ Growtheder Outreach Agent — Test Email",
            body=(
                "This is a test email from the Growtheder AI Outreach Agent.\n\n"
                "If you're reading this, your SMTP configuration is working correctly!\n\n"
                "— Growtheder BDO Team"
            ),
        )

    def __enter__(self):
        self.connect()
        return self


class IMAPBounceHandler:
    """Handles checking the inbox for bounce messages via IMAP."""

    def __init__(self, imap_host: str, imap_port: int, email_addr: str, password: str, use_ssl: bool = True):
        self.imap_host = imap_host
        self.imap_port = imap_port
        self.email_addr = email_addr
        self.password = password
        self.use_ssl = use_ssl
        self.connection = None

    def connect(self):
        """Establish IMAP connection."""
        try:
            if self.use_ssl:
                self.connection = imaplib.IMAP4_SSL(self.imap_host, self.imap_port)
            else:
                self.connection = imaplib.IMAP4(self.imap_host, self.imap_port)
            
            self.connection.login(self.email_addr, self.password)
            return True
        except Exception as e:
            console.print(f"[red]X IMAP connection failed: {e}[/red]")
            return False

    def disconnect(self):
        """Close IMAP connection."""
        if self.connection:
            try:
                self.connection.logout()
            except Exception:
                pass
            self.connection = None

    def check_for_bounces(self) -> list[str]:
        """
        Check the inbox for delivery failure notifications.
        Returns a list of failed email addresses.
        """
        if not self.connection and not self.connect():
            return []

        bounced_emails = []
        try:
            self.connection.select("INBOX")
            # Search for typical delivery failure subjects
            search_criteria = '(OR (SUBJECT "Delivery Status Notification (Failure)") (SUBJECT "Undelivered Mail Returned to Sender"))'
            _, messages = self.connection.search(None, search_criteria)
            
            for msg_id in messages[0].split():
                _, msg_data = self.connection.fetch(msg_id, "(RFC822)")
                raw_email = msg_data[0][1]
                msg = email.message_from_bytes(raw_email)
                
                # Try to extract the failed recipient from the bounce message
                # This is a simplified approach; real bounce handling can be very complex
                content = ""
                if msg.is_multipart():
                    for part in msg.walk():
                        if part.get_content_type() == "text/plain":
                            content += part.get_payload(decode=True).decode(errors='ignore')
                else:
                    content = msg.get_payload(decode=True).decode(errors='ignore')

                # Look for email patterns in the content that look like the target
                # Common patterns include "To: <email>" or "Final-Recipient: rfc822; <email>"
                matches = re.findall(r'[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}', content)
                for matched_email in matches:
                    if matched_email.lower() != self.email_addr.lower():
                        bounced_emails.append(matched_email.lower())

            return list(set(bounced_emails))
        except Exception as e:
            console.print(f"[red]X Error checking bounces: {e}[/red]")
            return []
        finally:
            self.disconnect()
