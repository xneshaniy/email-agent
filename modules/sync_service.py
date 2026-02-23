"""
Google Sheets Sync Service
Handles periodic fetching of prospect data from Google Sheets into the local SQLite database.
"""

import asyncio
import time
from datetime import datetime
from rich.console import Console
from modules.sheets import SheetsClient
from modules.scheduler import Scheduler
from config.settings import GOOGLE_SHEET_ID, GOOGLE_CREDENTIALS_FILE

console = Console()

async def sync_prospects():
    """Fetch new prospects from Google Sheets and add them to the local database."""
    console.print("[blue]i[/blue] Starting Google Sheets sync...")
    try:
        client = SheetsClient(GOOGLE_SHEET_ID, GOOGLE_CREDENTIALS_FILE)
        scheduler = Scheduler()
        
        # Read prospects from sheet
        # Filter for rows where Status is 'Pending' (or empty, as handled by sheets.py)
        prospects = client.read_prospects()
        
        if not prospects:
            console.print("[yellow]![/yellow] No new prospects found in Google Sheets")
            return 0

        added_count = 0
        for p in prospects:
            res = scheduler.add_prospect(
                email=p.get("Email", ""),
                name=p.get("Person Name", ""),
                company=p.get("Company Name", ""),
                website=p.get("Website", ""),
                industry=p.get("Industry", ""),
                service=p.get("Service", ""),
                sheet_row=p.get("_row_number", 0),
                status="Pending"
            )
            if res != -1:
                added_count += 1
                
        console.print(f"[green]✓[/green] Successfully synced {added_count} new prospects from Google Sheets")
        return added_count

    except Exception as e:
        console.print(f"[red]X Google Sheets sync failed: {e}[/red]")
        return 0

async def run_sync_scheduler(interval_minutes: int = 5):
    """Background loop to sync prospects periodically."""
    while True:
        await sync_prospects()
        console.print(f"[blue]i[/blue] Next sync in {interval_minutes} minutes...")
        await asyncio.sleep(interval_minutes * 60)
