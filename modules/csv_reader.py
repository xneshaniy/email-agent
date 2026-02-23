"""
CSV File Input Module
Reads prospect data from a CSV file exported from Google Sheets.
Alternative to Google Sheets API — no credentials needed.
"""

import csv
import os
from pathlib import Path
from datetime import datetime
from rich.console import Console

console = Console()

REQUIRED_COLUMNS = ["Person Name", "Email", "Company Name", "Website"]
CSV_PATH = Path(__file__).resolve().parent.parent / "data" / "prospects.csv"


class CSVClient:
    """Reads prospects from a CSV file. Drop-in replacement for SheetsClient."""

    def __init__(self, csv_path: str = None):
        self.csv_path = csv_path or str(CSV_PATH)
        self.header_row = []
        self.rows = []

        if not os.path.exists(self.csv_path):
            raise FileNotFoundError(
                f"CSV file not found: {self.csv_path}\n"
                "Export your Google Sheet as CSV:\n"
                "  Google Sheet -> File -> Download -> CSV (.csv)\n"
                f"Save it as: {self.csv_path}"
            )
        console.print(f"[green]OK[/green] Using CSV file: {os.path.basename(self.csv_path)}")

    def read_prospects(self, sheet_name: str = None) -> list[dict]:
        """
        Read all prospects from CSV.
        Returns a list of dicts, skipping rows with Status = sent/completed/skip.
        """
        prospects = []

        with open(self.csv_path, "r", encoding="utf-8-sig") as f:
            reader = csv.DictReader(f)
            self.header_row = reader.fieldnames or []

            # Validate required columns
            for col in REQUIRED_COLUMNS:
                if col not in self.header_row:
                    raise ValueError(
                        f"Missing required column: '{col}'\n"
                        f"Your CSV must have these columns: {REQUIRED_COLUMNS}\n"
                        f"Found columns: {self.header_row}"
                    )

            for row_idx, row in enumerate(reader, start=2):
                # Skip already processed rows
                status = (row.get("Status") or "").strip().lower()
                if status in ("sent", "completed", "skip"):
                    continue

                # Skip rows with no email
                if not (row.get("Email") or "").strip():
                    continue

                row["_row_number"] = row_idx
                prospects.append(row)

        console.print(
            f"[green]OK[/green] Found {len(prospects)} new prospects to process"
        )
        return prospects

    def update_status(
        self,
        row_number: int,
        status: str,
        followup_stage: int = 0,
        last_sent: str = "",
        sheet_name: str = None,
    ):
        """Update status in the CSV file for a specific row."""
        rows = []
        with open(self.csv_path, "r", encoding="utf-8-sig") as f:
            reader = csv.DictReader(f)
            fieldnames = list(reader.fieldnames or [])

            # Ensure status columns exist
            for col in ["Status", "Follow-Up Stage", "Last Sent"]:
                if col not in fieldnames:
                    fieldnames.append(col)

            for row in reader:
                rows.append(row)

        # Update the specific row (row_number is 2-indexed, rows list is 0-indexed)
        idx = row_number - 2
        if 0 <= idx < len(rows):
            rows[idx]["Status"] = status
            rows[idx]["Follow-Up Stage"] = str(followup_stage)
            rows[idx]["Last Sent"] = last_sent

        # Write back
        with open(self.csv_path, "w", encoding="utf-8", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=fieldnames)
            writer.writeheader()
            for row in rows:
                writer.writerow(row)

    def get_all_with_status(self, sheet_name: str = None) -> list[dict]:
        """Read ALL rows including those with status."""
        prospects = []
        with open(self.csv_path, "r", encoding="utf-8-sig") as f:
            reader = csv.DictReader(f)
            for row_idx, row in enumerate(reader, start=2):
                if (row.get("Email") or "").strip():
                    row["_row_number"] = row_idx
                    prospects.append(row)
        return prospects
