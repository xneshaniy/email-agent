"""
File Reader Module
Aggregates prospect data from multiple CSV and Excel files in the data directory.
"""

import os
import pandas as pd
from pathlib import Path
from rich.console import Console

console = Console()

REQUIRED_COLUMNS = ["Person Name", "Email", "Company Name"]

COLUMN_MAPPINGS = {
    "Person Name": ["Name", "Full Name", "Contact", "Person", "CEO Name", "CEO", "Founder"],
    "Email": ["Email Address", "Email", "Work Email", "Contact Email", "Company email"],
    "Personal Email": ["Personal Email", "Personal E-mail", "Personal", "Secondary Email", "2nd Email"],
    "Company Name": ["Company", "Organization", "Firm", "Business", "Account Name", "Portfolio Company"],
    "Website": ["Website", "Domain", "URL", "Web", "Company Domain"],
    "Linkedin": ["Linkedin", "LinkedIn Profile", "LinkedIn URL", "LI", "social_linkedin"]
}

class FileReaderClient:
    """Unified client for reading prospects from CSV and Excel files."""

    def __init__(self, data_dir: str = None):
        self.data_dir = data_dir or os.path.join(os.path.dirname(os.path.dirname(__file__)), "data")
        self.files = []
        self._refresh_file_list()

    def _refresh_file_list(self):
        """Scan the data directory for supported files."""
        if not os.path.exists(self.data_dir):
            os.makedirs(self.data_dir)
            
        self.files = [
            f for f in os.listdir(self.data_dir) 
            if f.endswith(('.csv', '.xlsx', '.xls'))
        ]

    def read_all_prospects(self) -> list[dict]:
        """Read prospects from all found files and aggregate them."""
        self._refresh_file_list()
        all_prospects = []
        
        for filename in self.files:
            file_path = os.path.join(self.data_dir, filename)
            try:
                if filename.endswith('.csv'):
                    df = pd.read_csv(file_path)
                else:
                    df = pd.read_excel(file_path)
                
                # Basic cleaning
                df.columns = [c.strip() for c in df.columns]
                
                # Dynamic Mapping
                column_map = {}
                for official, alternatives in COLUMN_MAPPINGS.items():
                    # Try exact match first
                    if official in df.columns:
                        column_map[official] = official
                        continue
                    # Try fuzzy start/contains
                    found = False
                    for col in df.columns:
                        col_lower = col.lower()
                        if any(alt.lower() in col_lower for alt in alternatives):
                            column_map[official] = col
                            found = True
                            break
                
                # Check for required columns
                missing = [col for col in REQUIRED_COLUMNS if col not in column_map]
                if missing:
                    console.print(f"[yellow]! Skipping {filename}: Could not find columns for {missing}[/yellow]")
                    continue

                # Rename columns for internal consistency
                df = df.rename(columns={v: k for k, v in column_map.items()})

                # Add file source metadata
                df['_source_file'] = filename
                
                # Replace NaN with empty strings for JSON compatibility
                df = df.fillna("")
                
                # Convert to dicts
                rows = df.to_dict('records')
                
                # Filter rows (already sent, missing email, etc.)
                for idx, row in enumerate(rows):
                    # Localize row number for this file (1-based, adjusted for header)
                    row['_row_number'] = idx + 2 
                    
                    status = str(row.get("Status", "")).strip().lower()
                    if status in ("sent", "completed", "skip"):
                        continue
                    
                    email = str(row.get("Email", "")).strip()
                    personal_email = str(row.get("Personal Email", "")).strip()
                    
                    has_business = bool(email and "@" in email)
                    has_personal = bool(personal_email and "@" in personal_email)
                    
                    if not has_business and not has_personal:
                        continue
                        
                    if has_business:
                        all_prospects.append(row)
                        
                    if has_personal:
                        personal_row = row.copy()
                        personal_row["Email"] = personal_email
                        # To differentiate internal tracking if needed
                        personal_row["_is_personal"] = True
                        all_prospects.append(personal_row)
                    
            except Exception as e:
                console.print(f"[red]X Error reading {filename}: {e}[/red]")
        
        console.print(f"[green]OK[/green] Found {len(all_prospects)} new prospects across {len(self.files)} files")
        return all_prospects

    def update_status(self, filename: str, row_number: int, status: str, followup_stage: int = 0, last_sent: str = ""):
        """Update status in a specific file."""
        file_path = os.path.join(self.data_dir, filename)
        try:
            if filename.endswith('.csv'):
                df = pd.read_csv(file_path)
                save_func = lambda d: d.to_csv(file_path, index=False)
            else:
                df = pd.read_excel(file_path)
                save_func = lambda d: d.to_excel(file_path, index=False)
            
            df.columns = [c.strip() for c in df.columns]
            
            # Ensure status columns exist
            for col in ["Status", "Follow-Up Stage", "Last Sent"]:
                if col not in df.columns:
                    df[col] = ""
            
            # Update specific row (row_number is 2-indexed in my system)
            idx = row_number - 2
            if 0 <= idx < len(df):
                df.at[idx, "Status"] = status
                df.at[idx, "Follow-Up Stage"] = str(followup_stage)
                df.at[idx, "Last Sent"] = last_sent
                save_func(df)
            else:
                console.print(f"[red]X Invalid row number {row_number} for {filename}[/red]")
                
        except Exception as e:
            console.print(f"[red]X Failed to update status in {filename}: {e}[/red]")

    def get_all_with_status_aggregate(self) -> list[dict]:
        """Aggregation for the dashboard view."""
        self._refresh_file_list()
        all_rows = []
        for filename in self.files:
            file_path = os.path.join(self.data_dir, filename)
            try:
                if filename.endswith('.csv'):
                    df = pd.read_csv(file_path)
                else:
                    df = pd.read_excel(file_path)
                
                df['_source_file'] = filename
                df = df.fillna("")
                all_rows.extend(df.to_dict('records'))
            except:
                pass
        return all_rows
