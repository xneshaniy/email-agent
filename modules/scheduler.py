"""
Follow-Up Scheduler Module
Tracks email campaigns in SQLite and manages follow-up scheduling.
"""

import sqlite3
import pymysql
import os
import json
from datetime import datetime, timedelta
from pathlib import Path
from rich.console import Console

console = Console()

DB_PATH = Path(__file__).resolve().parent.parent / "data" / "outreach.db"
DB_TYPE = os.getenv("DB_TYPE", "sqlite").lower()
DB_HOST = os.getenv("DB_HOST", "localhost")
DB_NAME = os.getenv("DB_NAME", "outreach")
DB_USER = os.getenv("DB_USER", "root")
DB_PASS = os.getenv("DB_PASS", "")


class Scheduler:
    """Manages follow-up tracking and scheduling via SQLite."""

    def __init__(self, db_path: str = None, followup_days: list = None):
        self.db_path = db_path or str(DB_PATH)
        self.followup_days = followup_days or [3, 6, 10, 15, 21]
        self._ensure_db()

    def _ensure_db(self):
        """Create database and tables if they don't exist."""
        if DB_TYPE == "sqlite":
            Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
        
        with self._conn() as conn:
            # Table definitions with small adjustments for MySQL
            id_type = "INTEGER PRIMARY KEY AUTO_INCREMENT" if DB_TYPE == "mysql" else "INTEGER PRIMARY KEY AUTOINCREMENT"
            text_type = "TEXT" if DB_TYPE == "sqlite" else "LONGTEXT" # Using LONGTEXT for sequence
            
            queries = [
                # Prospects table
                f"""
                CREATE TABLE IF NOT EXISTS prospects (
                    id {id_type},
                    name VARCHAR(255),
                    email VARCHAR(255) UNIQUE,
                    company VARCHAR(255),
                    service VARCHAR(255),
                    status VARCHAR(50) DEFAULT 'Pending',
                    error_message TEXT,
                    first_sent_date VARCHAR(100),
                    followup_stage INTEGER DEFAULT 0,
                    last_followup_date VARCHAR(100),
                    website VARCHAR(255),
                    industry VARCHAR(255),
                    sheet_row INTEGER,
                    email_sequence {text_type},
                    opens INTEGER DEFAULT 0,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
                """,
                # Send Log
                f"""
                CREATE TABLE IF NOT EXISTS send_log (
                    id {id_type},
                    campaign_id INTEGER,
                    stage INTEGER,
                    subject VARCHAR(255),
                    sent_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    success INTEGER DEFAULT 1,
                    error TEXT,
                    tracking_id VARCHAR(255)
                )
                """,
                # Tracking Log
                f"""
                CREATE TABLE IF NOT EXISTS tracking_logs (
                    id {id_type},
                    campaign_id INTEGER,
                    tracking_id VARCHAR(255),
                    ip_address VARCHAR(100),
                    user_agent TEXT,
                    opened_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
                """
            ]
            
            if DB_TYPE == "mysql":
                with conn.cursor() as cursor:
                    for q in queries:
                        cursor.execute(q)
            else:
                for q in queries:
                    conn.execute(q)
                conn.commit()
                
        console.print(f"[green]OK[/green] {DB_TYPE.upper()} Database ready")

    def _conn(self):
        if DB_TYPE == "mysql":
            return pymysql.connect(
                host=DB_HOST,
                user=DB_USER,
                password=DB_PASS,
                database=DB_NAME,
                cursorclass=pymysql.cursors.DictCursor,
                autocommit=True
            )
        return sqlite3.connect(self.db_path)

    def add_prospect(
        self,
        email: str,
        name: str = "",
        company: str = "",
        website: str = "",
        industry: str = "",
        service: str = "",
        sheet_row: int = 0,
        email_sequence: dict = None,
        status: str = "Pending"
    ) -> int:
        """
        Add or update a prospect.
        Returns the prospect ID.
        """
        now = datetime.now().isoformat()
        seq_json = json.dumps(email_sequence) if email_sequence else None
        
        try:
            with self._conn() as conn:
                if DB_TYPE == "mysql":
                    with conn.cursor() as cursor:
                        query = """
                        INSERT INTO prospects
                        (name, email, company, website, industry, service,
                         sheet_row, email_sequence, status, created_at)
                        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                        ON DUPLICATE KEY UPDATE
                            name = VALUES(name),
                            company = VALUES(company),
                            website = VALUES(website),
                            industry = VALUES(industry),
                            service = VALUES(service),
                            sheet_row = VALUES(sheet_row),
                            email_sequence = COALESCE(VALUES(email_sequence), email_sequence),
                            status = CASE WHEN status = 'Pending' THEN VALUES(status) ELSE status END
                        """
                        cursor.execute(query, (name, email, company, website, industry, service, sheet_row, seq_json, status, now))
                        conn.commit()
                        
                        cursor.execute("SELECT id FROM prospects WHERE email = %s", (email,))
                        res = cursor.fetchone()
                        return res['id'] if res else -1
                else:
                    cursor = conn.execute(
                        """
                        INSERT INTO prospects
                        (name, email, company, website, industry, service,
                         sheet_row, email_sequence, status, created_at)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        ON CONFLICT(email) DO UPDATE SET
                            name = excluded.name,
                            company = excluded.company,
                            website = excluded.website,
                            industry = excluded.industry,
                            service = excluded.service,
                            sheet_row = excluded.sheet_row,
                            email_sequence = COALESCE(excluded.email_sequence, prospects.email_sequence),
                            status = CASE WHEN prospects.status = 'Pending' THEN excluded.status ELSE prospects.status END
                        """,
                        (name, email, company, website, industry, service, sheet_row, seq_json, status, now),
                    )
                    conn.commit()
                    if cursor.lastrowid:
                        return cursor.lastrowid
                    
                    res = conn.execute("SELECT id FROM prospects WHERE email = ?", (email,)).fetchone()
                    return res[0]
        except Exception as e:
            console.print(f"[red]X Error adding prospect {email}: {e}[/red]")
            return -1

    def add_campaign(self, *args, **kwargs):
        """Legacy wrapper for add_prospect."""
        # Map old args to new ones if possible
        # email, person_name, company_name, website, industry, sheet_row, email_sequence
        email = kwargs.get('email') or args[0]
        name = kwargs.get('person_name') or (args[1] if len(args) > 1 else "")
        company = kwargs.get('company_name') or (args[2] if len(args) > 2 else "")
        website = kwargs.get('website') or (args[3] if len(args) > 3 else "")
        industry = kwargs.get('industry') or (args[4] if len(args) > 4 else "")
        sheet_row = kwargs.get('sheet_row') or (args[5] if len(args) > 5 else 0)
        seq = kwargs.get('email_sequence') or (args[6] if len(args) > 6 else None)
        
        return self.add_prospect(
            email=email, name=name, company=company, website=website, 
            industry=industry, sheet_row=sheet_row, email_sequence=seq,
            status="Sent" # Initially sent when adding a campaign in the old flow
        )

    def get_due_followups(self) -> list[dict]:
        """Get all prospects that have follow-ups due. (Simplified logic for now)"""
        # User requested manual follow-ups, but let's keep a way to suggest them
        with self._conn() as conn:
            if DB_TYPE == "mysql":
                with conn.cursor() as cursor:
                    cursor.execute(
                        """
                        SELECT * FROM prospects
                        WHERE status = 'Sent'
                        AND followup_stage < 3
                        """
                    )
                    return cursor.fetchall()
            else:
                conn.row_factory = sqlite3.Row
                rows = conn.execute(
                    """
                    SELECT * FROM prospects
                    WHERE status = 'Sent'
                    AND followup_stage < 3
                    """
                ).fetchall()
                return [dict(row) for row in rows]

    def advance_stage(self, prospect_id: int, success: bool, subject: str, error: str = ""):
        """Advance the follow-up stage for a prospect."""
        now = datetime.now().isoformat()

        with self._conn() as conn:
            if DB_TYPE == "mysql":
                with conn.cursor() as cursor:
                    cursor.execute("SELECT * FROM prospects WHERE id = %s", (prospect_id,))
                    prospect = cursor.fetchone()
                    if not prospect: return

                    new_stage = prospect['followup_stage'] + 1
                    
                    cursor.execute(
                        "INSERT INTO send_log (campaign_id, stage, subject, success, error, tracking_id) VALUES (%s, %s, %s, %s, %s, %s)",
                        (prospect_id, new_stage, subject, 1 if success else 0, error, f"{prospect_id}_{new_stage}")
                    )

                    if success:
                        cursor.execute(
                            "UPDATE prospects SET followup_stage = %s, last_followup_date = %s, status = 'Sent', first_sent_date = COALESCE(first_sent_date, %s) WHERE id = %s",
                            (new_stage, now, now, prospect_id)
                        )
                    else:
                        cursor.execute("UPDATE prospects SET error_message = %s WHERE id = %s", (error, prospect_id))
            else:
                prospect = conn.execute("SELECT * FROM prospects WHERE id = ?", (prospect_id,)).fetchone()
                if not prospect: return

                new_stage = prospect[8] + 1
                conn.execute(
                    "INSERT INTO send_log (campaign_id, stage, subject, success, error, tracking_id) VALUES (?, ?, ?, ?, ?, ?)",
                    (prospect_id, new_stage, subject, 1 if success else 0, error, f"{prospect_id}_{new_stage}")
                )

                if success:
                    conn.execute(
                        "UPDATE prospects SET followup_stage = ?, last_followup_date = ?, status = 'Sent', first_sent_date = COALESCE(first_sent_date, ?) WHERE id = ?",
                        (new_stage, now, now, prospect_id)
                    )
                else:
                    conn.execute("UPDATE prospects SET error_message = ? WHERE id = ?", (error, prospect_id))
                conn.commit()

    def get_email_for_stage(self, prospect: dict, stage: int) -> dict:
        """Get the email subject/body for a specific follow-up stage."""
        if not prospect.get("email_sequence"):
            return None
        sequence = json.loads(prospect["email_sequence"])
        followups = sequence.get("followups", [])
        if stage <= len(followups):
            return followups[stage - 1]
        return None

    def get_stats(self) -> dict:
        """Get detailed statistics."""
        with self._conn() as conn:
            if DB_TYPE == "mysql":
                with conn.cursor() as cursor:
                    cursor.execute("SELECT COUNT(*) as cnt FROM prospects")
                    total = cursor.fetchone()['cnt'] or 0
                    cursor.execute("SELECT COUNT(*) as cnt FROM prospects WHERE status = 'Sent'")
                    sent = cursor.fetchone()['cnt'] or 0
                    cursor.execute("SELECT COUNT(*) as cnt FROM prospects WHERE status = 'Failed'")
                    failed = cursor.fetchone()['cnt'] or 0
                    cursor.execute("SELECT COUNT(*) as cnt FROM prospects WHERE status = 'Replied'")
                    replied = cursor.fetchone()['cnt'] or 0
                    cursor.execute("SELECT COUNT(*) as cnt FROM prospects WHERE status = 'Pending'")
                    pending = cursor.fetchone()['cnt'] or 0
                    cursor.execute("SELECT COUNT(*) as cnt FROM send_log WHERE stage > 1 AND success = 1")
                    followups_sent = cursor.fetchone()['cnt'] or 0
                    cursor.execute("SELECT SUM(opens) as sm FROM prospects")
                    opens = cursor.fetchone()['sm'] or 0
            else:
                total = conn.execute("SELECT COUNT(*) FROM prospects").fetchone()[0] or 0
                sent = conn.execute("SELECT COUNT(*) FROM prospects WHERE status = 'Sent'").fetchone()[0] or 0
                failed = conn.execute("SELECT COUNT(*) FROM prospects WHERE status = 'Failed'").fetchone()[0] or 0
                replied = conn.execute("SELECT COUNT(*) FROM prospects WHERE status = 'Replied'").fetchone()[0] or 0
                pending = conn.execute("SELECT COUNT(*) FROM prospects WHERE status = 'Pending'").fetchone()[0] or 0
                followups_sent = conn.execute("SELECT COUNT(*) FROM send_log WHERE stage > 1 AND success = 1").fetchone()[0] or 0
                opens = conn.execute("SELECT SUM(opens) FROM prospects").fetchone()[0] or 0

            return {
                "total_campaigns": total,
                "active": sent,
                "completed": replied,
                "emails_sent": sent + followups_sent,
                "failed": failed,
                "followups_due": len(self.get_due_followups()),
                "total_prospects": total,
            }

    def get_campaign_by_email(self, email: str) -> dict | None:
        """Look up a prospect by email."""
        with self._conn() as conn:
            if DB_TYPE == "mysql":
                with conn.cursor() as cursor:
                    cursor.execute("SELECT * FROM prospects WHERE email = %s", (email,))
                    return cursor.fetchone()
            else:
                conn.row_factory = sqlite3.Row
                row = conn.execute("SELECT * FROM prospects WHERE email = ?", (email,)).fetchone()
                return dict(row) if row else None

    def mark_replied(self, prospect_id: int):
        """Mark a prospect as replied."""
        now = datetime.now().isoformat()
        with self._conn() as conn:
            if DB_TYPE == "mysql":
                with conn.cursor() as cursor:
                    cursor.execute("UPDATE prospects SET status = 'Replied', last_followup_date = %s WHERE id = %s", (now, prospect_id))
            else:
                conn.execute("UPDATE prospects SET status = 'Replied', last_followup_date = ? WHERE id = ?", (now, prospect_id))
                conn.commit()

    def delete_prospects(self, ids: list[int]):
        """Bulk delete prospects."""
        if not ids: return
        placeholders = ",".join(["%s" if DB_TYPE == "mysql" else "?"] * len(ids))
        with self._conn() as conn:
            if DB_TYPE == "mysql":
                with conn.cursor() as cursor:
                    cursor.execute(f"DELETE FROM prospects WHERE id IN ({placeholders})", ids)
                    cursor.execute(f"DELETE FROM send_log WHERE campaign_id IN ({placeholders})", ids)
                    cursor.execute(f"DELETE FROM tracking_logs WHERE campaign_id IN ({placeholders})", ids)
            else:
                conn.execute(f"DELETE FROM prospects WHERE id IN ({placeholders})", ids)
                conn.execute(f"DELETE FROM send_log WHERE campaign_id IN ({placeholders})", ids)
                conn.execute(f"DELETE FROM tracking_logs WHERE campaign_id IN ({placeholders})", ids)
                conn.commit()

    def log_open(self, tracking_id: str, ip: str = "", user_agent: str = ""):
        """Log an email open event."""
        try:
            prospect_id = int(tracking_id.split("_")[0])
            now = datetime.now().isoformat()
            with self._conn() as conn:
                if DB_TYPE == "mysql":
                    with conn.cursor() as cursor:
                        cursor.execute(
                            "INSERT INTO tracking_logs (campaign_id, tracking_id, ip_address, user_agent) VALUES (%s, %s, %s, %s)",
                            (prospect_id, tracking_id, ip, user_agent)
                        )
                        cursor.execute(
                            "UPDATE prospects SET opens = opens + 1, last_followup_date = %s WHERE id = %s",
                            (now, prospect_id)
                        )
                else:
                    conn.execute(
                        "INSERT INTO tracking_logs (campaign_id, tracking_id, ip_address, user_agent) VALUES (?, ?, ?, ?)",
                        (prospect_id, tracking_id, ip, user_agent)
                    )
                    conn.execute(
                        "UPDATE prospects SET opens = opens + 1, last_followup_date = ? WHERE id = ?",
                        (now, prospect_id)
                    )
                    conn.commit()
                return True
        except Exception as e:
            console.print(f"[red]X Error logging open: {e}[/red]")
            return False

    def get_all_prospects(self, search: str = "", status: str = "") -> list[dict]:
        """Fetch all prospects with optional search/filter."""
        query = "SELECT * FROM prospects WHERE 1=1"
        params = []
        
        if search:
            if DB_TYPE == "mysql":
                query += " AND (name LIKE %s OR email LIKE %s OR company LIKE %s)"
            else:
                query += " AND (name LIKE ? OR email LIKE ? OR company LIKE ?)"
            search_param = f"%{search}%"
            params.extend([search_param, search_param, search_param])
            
        if status:
            query += " AND status = " + ("%s" if DB_TYPE == "mysql" else "?")
            params.append(status)
            
        query += " ORDER BY created_at DESC"
        
        with self._conn() as conn:
            if DB_TYPE == "mysql":
                with conn.cursor() as cursor:
                    cursor.execute(query, params)
                    return cursor.fetchall()
            else:
                conn.row_factory = sqlite3.Row
                rows = conn.execute(query, params).fetchall()
                return [dict(row) for row in rows]
