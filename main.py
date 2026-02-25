"""
Growtheder AI Email Outreach Agent
===================================
Main CLI orchestrator. Reads prospects from Google Sheets, researches
companies via AI, generates personalized emails, and sends them with
automated follow-up sequences.

Usage:
    python main.py run              Full pipeline: research -> generate -> send
    python main.py run --dry-run    Everything except actually sending
    python main.py followup         Send due follow-up emails
    python main.py status           Show campaign dashboard
    python main.py test             Send a test email to yourself
"""

import os
os.environ["PYTHONIOENCODING"] = "utf-8"

import sys
import time
import argparse
from datetime import datetime
from rich.console import Console
from rich.table import Table
from rich.panel import Panel
from rich.progress import Progress, SpinnerColumn, TextColumn

# Add project root to path
from config.settings import (
    SMTP_HOST, SMTP_PORT, SMTP_EMAIL, SMTP_PASSWORD, SMTP_USE_SSL,
    SENDER_NAME, OPENAI_API_KEY, SEARCHAPI_API_KEY, GOOGLE_SHEET_ID, GOOGLE_CREDENTIALS_FILE,
    DELAY_BETWEEN_EMAILS, FOLLOWUP_DAYS, HTML_SIGNATURE, validate,
)
from modules.sheets import SheetsClient
from modules.file_reader import FileReaderClient
from modules.researcher import scrape_website, analyze_company, search_company
from modules.email_generator import generate_email_sequence
from modules.sender import EmailSender
from modules.scheduler import Scheduler

console = Console()


def print_banner():
    console.print(
        Panel(
            "[bold cyan]Growtheder AI Email Outreach Agent[/bold cyan]\n"
            "[dim]Automated cold email campaigns powered by OpenAI & Search API[/dim]",
            border_style="cyan",
            padding=(1, 4),
        )
    )


def _get_data_client():
    """Auto-detect: use Google Sheets API if credentials exist, otherwise CSV."""
    creds_path = GOOGLE_CREDENTIALS_FILE
    csv_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "prospects.csv")

    if os.path.exists(creds_path):
        console.print("[dim]Using Google Sheets API[/dim]")
        return SheetsClient(GOOGLE_SHEET_ID, creds_path)
    else:
        # Defaults to local file scanning (CSV + Excel)
        return FileReaderClient()


def cmd_run(dry_run: bool = False):
    """Full pipeline: Read sheet -> Research -> Generate -> Send."""
    validate()
    print_banner()

    if dry_run:
        console.print("[yellow]DRY RUN MODE -- No emails will be sent[/yellow]\n")

    # 1. Load prospects (auto-detect: Google Sheets or Multi-File)
    console.print("\n[bold]Step 1:[/bold] Loading prospects...")
    data_client = _get_data_client()
    
    if hasattr(data_client, 'read_all_prospects'):
        prospects = data_client.read_all_prospects()
    else:
        prospects = data_client.read_prospects()

    if not prospects:
        console.print("[yellow]No new prospects to process.[/yellow]")
        return

    # 2. Initialize modules
    scheduler = Scheduler(followup_days=FOLLOWUP_DAYS)
    sender = None
    if not dry_run:
        sender = EmailSender(
            smtp_host=SMTP_HOST,
            smtp_port=SMTP_PORT,
            email=SMTP_EMAIL,
            password=SMTP_PASSWORD,
            sender_name=SENDER_NAME,
            use_ssl=SMTP_USE_SSL,
            signature=HTML_SIGNATURE,
        )
        if not sender.connect():
            console.print("[red]Failed to connect to SMTP. Aborting.[/red]")
            return

    # 3. Process each prospect
    console.print(f"\n[bold]Step 2:[/bold] Processing {len(prospects)} prospects...\n")

    sent_count = 0
    error_count = 0
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M")

    for i, prospect in enumerate(prospects, 1):
        name = prospect.get("Person Name", "Unknown")
        company = prospect.get("Company Name", "Unknown")
        email = prospect.get("Email", "")
        website = prospect.get("Website", "")

        console.rule(f"[bold]Prospect {i}/{len(prospects)}: {name} @ {company}[/bold]")

        # Skip if already in scheduler
        existing = scheduler.get_campaign_by_email(email)
        if existing:
            console.print(f"[yellow]! Already in campaign, skipping[/yellow]")
            continue

        # Research the company
        search_data = None
        if SEARCHAPI_API_KEY:
            search_query = f"{company} {prospect.get('Industry', '')} official website"
            console.print(f"[dim]Searching for {company}...[/dim]")
            search_data = search_company(search_query, SEARCHAPI_API_KEY)
            
            # If website is missing, try to find it from search
            if not website and search_data.get("found_website"):
                website = search_data["found_website"]
                console.print(f"  [dim]Found website: {website}[/dim]")

        console.print("[dim]Researching company website...[/dim]")
        website_data = scrape_website(website) if website else {
            "url": "", "title": "", "description": "",
            "headings": [], "text": "", "social_links": [], "error": "No website provided",
        }

        console.print("[dim]Analyzing with AI...[/dim]")
        analysis = analyze_company(prospect, website_data, OPENAI_API_KEY, search_data=search_data)

        # Show analysis summary
        console.print(f"  [cyan]What they do:[/cyan] {analysis.get('WHAT_THEY_DO', 'N/A')[:100]}")
        console.print(f"  [cyan]Gap:[/cyan] {analysis.get('GROWTH_GAP_1', 'N/A')[:100]}")
        console.print(f"  [cyan]Opportunity:[/cyan] {analysis.get('MEASURABLE_OPPORTUNITY', 'N/A')[:100]}")

        # Generate email sequence
        console.print("[dim]Generating personalized emails...[/dim]")
        email_sequence = generate_email_sequence(prospect, analysis, OPENAI_API_KEY)

        if not email_sequence or not email_sequence.get("initial"):
            console.print("[red]X Failed to generate emails, skipping[/red]")
            error_count += 1
            continue

        # A/B Testing: Determine variant (simple rotation)
        variant_id = "A" if i % 2 == 1 else "B"
        initial = email_sequence["initial"]
        spam_score = initial.get("spam_score", 0.0)

        # Preview the initial email
        console.print(f"\n  [bold cyan]Variant:[/bold cyan] {variant_id} | [bold cyan]Spam Score:[/bold cyan] {spam_score}/10")
        console.print(f"  [bold magenta]Subject:[/bold magenta] {initial['subject']}")
        console.print(f"  [dim]{initial['body'][:200]}...[/dim]\n")

        if spam_score > 7.0:
            console.print("[yellow]! High spam risk detected. Consider manual review.[/yellow]")

        # Send the initial email
        if not dry_run:
            success = sender.send_email(
                to_email=email,
                to_name=name,
                subject=initial["subject"],
                body=initial["body"],
                tracking_id=f"T_{i}_{variant_id}" # Simple tracking ID with variant
            )

            if success:
                sent_count += 1
                # Track in scheduler
                campaign_id = scheduler.add_prospect(
                    email=email,
                    name=name,
                    company=company,
                    website=website,
                    industry=prospect.get("Industry", ""),
                    sheet_row=prospect.get("_row_number", 0),
                    email_sequence=email_sequence,
                    status="Sent",
                    variant_id=variant_id,
                    spam_score=spam_score
                )

                # Update Status Source
                if hasattr(data_client, 'update_status'):
                    # FileReaderClient needs filename
                    data_client.update_status(
                        filename=prospect.get('_source_file', 'prospects.csv'),
                        row_number=prospect["_row_number"],
                        status="Sent",
                        followup_stage=0,
                        last_sent=now_str,
                    )
                else:
                    data_client.update_status(
                        row_number=prospect["_row_number"],
                        status="Sent",
                        followup_stage=0,
                        last_sent=now_str,
                    )

                # Rate limiting delay
                if i < len(prospects):
                    console.print(
                        f"[dim]Waiting {DELAY_BETWEEN_EMAILS}s before next email...[/dim]"
                    )
                    time.sleep(DELAY_BETWEEN_EMAILS)
            else:
                error_count += 1
                sheets.update_status(
                    row_number=prospect["_row_number"],
                    status="Failed",
                    followup_stage=0,
                    last_sent=datetime.now().strftime("%Y-%m-%d %H:%M"),
                )
        else:
            sent_count += 1
            console.print("[green]OK (Dry run -- would send here)[/green]")

    # Clean up
    if sender:
        sender.disconnect()

    # Summary
    console.print("\n")
    console.print(
        Panel(
            f"[bold green]Done![/bold green]\n\n"
            f"  Emails {'generated' if dry_run else 'sent'}: [bold]{sent_count}[/bold]\n"
            f"  Errors: [bold]{error_count}[/bold]\n"
            f"  Follow-ups scheduled: [bold]{sent_count * len(FOLLOWUP_DAYS)}[/bold]",
            title="Campaign Summary",
            border_style="green",
        )
    )


def cmd_followup():
    """Check and send due follow-up emails."""
    validate()
    print_banner()
    console.print("\n[bold]Checking for due follow-ups...[/bold]\n")

    scheduler = Scheduler(followup_days=FOLLOWUP_DAYS)
    due = scheduler.get_due_followups()

    if not due:
        console.print("[green]OK - No follow-ups due right now.[/green]")
        stats = scheduler.get_stats()
        console.print(f"[dim]Active campaigns: {stats['active']} | Next follow-up check recommended later[/dim]")
        return

    console.print(f"[cyan]Found {len(due)} follow-ups due[/cyan]\n")

    # Connect to SMTP and Sheets
    sender = EmailSender(
        smtp_host=SMTP_HOST,
        smtp_port=SMTP_PORT,
        email=SMTP_EMAIL,
        password=SMTP_PASSWORD,
        sender_name=SENDER_NAME,
        use_ssl=SMTP_USE_SSL,
        signature=HTML_SIGNATURE,
    )
    if not sender.connect():
        console.print("[red]Failed to connect to SMTP. Aborting.[/red]")
        return

    sheets = _get_data_client()

    sent_count = 0
    for campaign in due:
        next_stage = campaign["current_stage"] + 1
        email_data = scheduler.get_email_for_stage(campaign, next_stage)

        if not email_data:
            console.print(f"[yellow]! No email for stage {next_stage} of {campaign['email']}[/yellow]")
            scheduler.mark_completed(campaign["id"])
            continue

        console.print(
            f"  Sending follow-up {next_stage} to "
            f"[bold]{campaign['person_name']}[/bold] <{campaign['email']}>"
        )

        success = sender.send_email(
            to_email=campaign["email"],
            to_name=campaign["person_name"],
            subject=email_data["subject"],
            body=email_data["body"],
        )

        scheduler.advance_stage(
            campaign_id=campaign["id"],
            success=success,
            subject=email_data["subject"],
            error="" if success else "Send failed",
        )

        if success:
            sent_count += 1
            # Update sheet
            now_str = datetime.now().strftime("%Y-%m-%d %H:%M")
            if campaign["sheet_row"]:
                try:
                    sheets.update_status(
                        row_number=campaign["sheet_row"],
                        status=f"Follow-up {next_stage}",
                        followup_stage=next_stage,
                        last_sent=now_str,
                    )
                except Exception:
                    pass  # Don't fail if sheet update fails

            # Rate limit
            time.sleep(DELAY_BETWEEN_EMAILS)

    sender.disconnect()

    console.print(f"\n[green]OK - Sent {sent_count}/{len(due)} follow-ups[/green]")


def cmd_status():
    """Show campaign dashboard."""
    print_banner()

    try:
        scheduler = Scheduler(followup_days=FOLLOWUP_DAYS)
    except Exception:
        console.print("[yellow]No campaigns yet. Run 'python main.py run' first.[/yellow]")
        return

    stats = scheduler.get_stats()

    table = Table(title="Campaign Dashboard", border_style="cyan")
    table.add_column("Metric", style="bold")
    table.add_column("Value", justify="right")

    table.add_row("Total Campaigns", str(stats["total_campaigns"]))
    table.add_row("Active", f"[green]{stats['active']}[/green]")
    table.add_row("Completed", str(stats["completed"]))
    table.add_row("Total Emails Sent", f"[cyan]{stats['emails_sent']}[/cyan]")
    table.add_row("Failed Sends", f"[red]{stats['failed']}[/red]" if stats["failed"] else "0")
    table.add_row("Follow-ups Due Now", f"[yellow]{stats['followups_due']}[/yellow]")

    console.print()
    console.print(table)
    console.print()

    if stats["followups_due"] > 0:
        console.print(
            f"[yellow]>> Run 'python main.py followup' to send "
            f"{stats['followups_due']} due follow-ups[/yellow]"
        )


def cmd_test():
    """Send a test email to verify SMTP works."""
    validate()
    print_banner()
    console.print("\n[bold]Sending test email...[/bold]\n")

    sender = EmailSender(
        smtp_host=SMTP_HOST,
        smtp_port=SMTP_PORT,
        email=SMTP_EMAIL,
        password=SMTP_PASSWORD,
        sender_name=SENDER_NAME,
        use_ssl=SMTP_USE_SSL,
        signature=HTML_SIGNATURE,
    )

    if sender.connect():
        if sender.send_test():
            console.print(
                f"\n[green]OK - Test email sent to {SMTP_EMAIL}[/green]"
            )
            console.print("[dim]Check your Roundcube inbox.[/dim]")
        else:
            console.print("[red]X Test email failed[/red]")
        sender.disconnect()
    else:
        console.print("[red]X Could not connect to SMTP server[/red]")


def main():
    parser = argparse.ArgumentParser(
        description="Growtheder AI Email Outreach Agent",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Commands:
  run              Read sheet -> Research -> Generate -> Send initial emails
  run --dry-run    Process everything but don't actually send
  followup         Send due follow-up emails  
  status           Show campaign dashboard
  test             Send a test email to verify SMTP
        """,
    )
    parser.add_argument(
        "command",
        choices=["run", "followup", "status", "test"],
        help="Command to execute",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Process without sending (for run command)",
    )

    args = parser.parse_args()

    try:
        if args.command == "run":
            cmd_run(dry_run=args.dry_run)
        elif args.command == "followup":
            cmd_followup()
        elif args.command == "status":
            cmd_status()
        elif args.command == "test":
            cmd_test()
    except KeyboardInterrupt:
        console.print("\n[yellow]Interrupted by user[/yellow]")
        sys.exit(0)
    except EnvironmentError as e:
        console.print(f"\n[red]Configuration Error:[/red] {e}")
        sys.exit(1)
    except FileNotFoundError as e:
        console.print(f"\n[red]File Not Found:[/red] {e}")
        sys.exit(1)
    except Exception as e:
        console.print(f"\n[red]Error:[/red] {e}")
        console.print("[dim]Run with --help for usage information[/dim]")
        sys.exit(1)


if __name__ == "__main__":
    main()
