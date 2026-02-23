"""
Google Sheets Integration Module
Reads prospect data and writes back email status updates.
"""

import os
from google.oauth2 import service_account
from googleapiclient.discovery import build
from rich.console import Console

console = Console()

# Required columns in the Google Sheet
REQUIRED_COLUMNS = ["Person Name", "Email", "Company Name", "Website"]
OPTIONAL_COLUMNS = ["Industry", "Other Notes"]
STATUS_COLUMNS = ["Status", "Follow-Up Stage", "Last Sent"]


class SheetsClient:
    """Handles reading/writing prospect data from Google Sheets."""

    def __init__(self, sheet_id: str, credentials_file: str):
        self.sheet_id = sheet_id
        self.credentials_file = credentials_file
        self.service = None
        self.header_row = []
        self._connect()

    def _connect(self):
        """Authenticate and connect to Google Sheets API."""
        if not os.path.exists(self.credentials_file):
            raise FileNotFoundError(
                f"Google credentials file not found: {self.credentials_file}\n"
                "Download your service account JSON key from Google Cloud Console\n"
                "and place it at: config/credentials.json"
            )

        scopes = ["https://www.googleapis.com/auth/spreadsheets"]
        creds = service_account.Credentials.from_service_account_file(
            self.credentials_file, scopes=scopes
        )
        self.service = build("sheets", "v4", credentials=creds)
        console.print("[green]OK[/green] Connected to Google Sheets")

    def _get_sheet(self):
        return self.service.spreadsheets()

    def read_prospects(self, sheet_name: str = "Sheet1") -> list[dict]:
        """
        Read all prospects from the sheet.
        Returns a list of dicts with prospect data.
        Only returns rows where Status is empty (not yet processed).
        """
        result = (
            self._get_sheet()
            .values()
            .get(spreadsheetId=self.sheet_id, range=f"{sheet_name}!A1:Z1000")
            .execute()
        )

        values = result.get("values", [])
        if not values:
            console.print("[yellow]![/yellow] Sheet is empty")
            return []

        # First row is header
        self.header_row = values[0]

        # Ensure required columns exist
        for col in REQUIRED_COLUMNS:
            if col not in self.header_row:
                raise ValueError(
                    f"Missing required column: '{col}'\n"
                    f"Your sheet must have these columns: {REQUIRED_COLUMNS}"
                )

        # Add status columns if they don't exist
        new_cols = []
        for col in STATUS_COLUMNS:
            if col not in self.header_row:
                new_cols.append(col)

        if new_cols:
            self.header_row.extend(new_cols)
            self._get_sheet().values().update(
                spreadsheetId=self.sheet_id,
                range=f"{sheet_name}!A1",
                valueInputOption="RAW",
                body={"values": [self.header_row]},
            ).execute()
            console.print(
                f"[blue]i[/blue] Added columns: {', '.join(new_cols)}"
            )

        # Parse rows into dicts
        prospects = []
        for row_idx, row in enumerate(values[1:], start=2):
            # Pad row to match header length
            row += [""] * (len(self.header_row) - len(row))
            prospect = dict(zip(self.header_row, row))
            prospect["_row_number"] = row_idx  # Track row for updates

            # Skip already processed rows
            status = prospect.get("Status", "").strip().lower()
            if status in ("sent", "completed", "skip"):
                continue

            # Skip rows with no email
            if not prospect.get("Email", "").strip():
                continue

            prospects.append(prospect)

        console.print(
            f"[green]✓[/green] Found {len(prospects)} new prospects to process"
        )
        return prospects

    def update_status(
        self,
        row_number: int,
        status: str,
        followup_stage: int = 0,
        last_sent: str = "",
        sheet_name: str = "Sheet1",
    ):
        """Update the status columns for a specific row."""
        status_col_idx = self.header_row.index("Status")
        followup_col_idx = self.header_row.index("Follow-Up Stage")
        last_sent_col_idx = self.header_row.index("Last Sent")

        # Convert column indices to A1 notation
        def col_letter(idx):
            return chr(65 + idx) if idx < 26 else chr(64 + idx // 26) + chr(65 + idx % 26)

        updates = [
            {
                "range": f"{sheet_name}!{col_letter(status_col_idx)}{row_number}",
                "values": [[status]],
            },
            {
                "range": f"{sheet_name}!{col_letter(followup_col_idx)}{row_number}",
                "values": [[str(followup_stage)]],
            },
            {
                "range": f"{sheet_name}!{col_letter(last_sent_col_idx)}{row_number}",
                "values": [[last_sent]],
            },
        ]

        self._get_sheet().values().batchUpdate(
            spreadsheetId=self.sheet_id,
            body={"valueInputOption": "RAW", "data": updates},
        ).execute()

    def get_all_with_status(self, sheet_name: str = "Sheet1") -> list[dict]:
        """Read ALL rows including those with status (for follow-up checking)."""
        result = (
            self._get_sheet()
            .values()
            .get(spreadsheetId=self.sheet_id, range=f"{sheet_name}!A1:Z1000")
            .execute()
        )

        values = result.get("values", [])
        if not values:
            return []

        self.header_row = values[0]
        prospects = []
        for row_idx, row in enumerate(values[1:], start=2):
            row += [""] * (len(self.header_row) - len(row))
            prospect = dict(zip(self.header_row, row))
            prospect["_row_number"] = row_idx
            if prospect.get("Email", "").strip():
                prospects.append(prospect)

        return prospects
