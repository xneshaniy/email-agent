"""
Follow-Up Scheduler Module
Tracks email campaigns in SQLite/MySQL and manages follow-up scheduling.
"""

import sqlite3
import pymysql
import os
import json
from datetime import datetime, timedelta
from pathlib import Path
from rich.console import Console
from contextlib import contextmanager

console = Console()

# === DB CONFIG (Loaded at runtime) ===
def get_db_config():
    db_type = os.getenv("DB_TYPE", "sqlite").lower()
    return {
        "type": db_type,
        "host": os.getenv("DB_HOST", "localhost"),
        "name": os.getenv("DB_NAME", "outreach"),
        "user": os.getenv("DB_USER", "root"),
        "pass": os.getenv("DB_PASS", ""),
        "path": Path(__file__).resolve().parent.parent / "data" / "outreach.db"
    }


class Scheduler:
    """Manages follow-up tracking and scheduling."""

    def __init__(self, db_path: str = None, followup_days: list = None):
        config = get_db_config()
        self.db_path = db_path or str(config["path"])
        self.followup_days = followup_days or [3, 6, 10, 15, 21]
        self._ensure_db()

    def _ensure_db(self):
        """Create database and tables if they don't exist."""
        config = get_db_config()
        if config["type"] == "sqlite":
            Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
        
        with self._conn() as conn:
            # Table definitions
            id_type = "INTEGER PRIMARY KEY AUTO_INCREMENT" if config["type"] == "mysql" else "INTEGER PRIMARY KEY AUTOINCREMENT"
            text_type = "TEXT" if config["type"] == "sqlite" else "LONGTEXT"
            
            queries = [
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
                    variant_id VARCHAR(50) DEFAULT 'A',
                    spam_score FLOAT DEFAULT 0.0,
                    sequence_id INTEGER,
                    owner_id INTEGER, -- Linked to users table
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
                """,
                f"""
                CREATE TABLE IF NOT EXISTS send_log (
                    id {id_type},
                    campaign_id INTEGER,
                    stage INTEGER,
                    subject VARCHAR(255),
                    sent_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    success INTEGER DEFAULT 1,
                    error TEXT,
                    tracking_id VARCHAR(255),
                    variant_id VARCHAR(50) DEFAULT 'A'
                )
                """,
                f"""
                CREATE TABLE IF NOT EXISTS tracking_logs (
                    id {id_type},
                    campaign_id INTEGER,
                    tracking_id VARCHAR(255),
                    ip_address VARCHAR(100),
                    user_agent TEXT,
                    opened_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
                """,
                # SMTP Accounts Table
                f"""
                CREATE TABLE IF NOT EXISTS accounts (
                    id {id_type},
                    email VARCHAR(255) UNIQUE,
                    password VARCHAR(255),
                    smtp_host VARCHAR(255),
                    smtp_port INTEGER,
                    sender_name VARCHAR(255),
                    use_ssl BOOLEAN DEFAULT 1,
                    daily_limit INTEGER DEFAULT 50,
                    sent_today INTEGER DEFAULT 0,
                    last_used TIMESTAMP,
                    is_active BOOLEAN DEFAULT 1
                )
                """,
                # Campaign Sequences
                f"""
                CREATE TABLE IF NOT EXISTS sequences (
                    id {id_type},
                    name VARCHAR(255) UNIQUE,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
                """,
                # Email Templates for Sequences
                f"""
                CREATE TABLE IF NOT EXISTS templates (
                    id {id_type},
                    sequence_id INTEGER,
                    stage INTEGER,
                    subject VARCHAR(255),
                    body {text_type},
                    delay_days INTEGER DEFAULT 3,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
                """,
                # CRM Settings
                f"""
                CREATE TABLE IF NOT EXISTS crm_settings (
                    id {id_type},
                    crm_type VARCHAR(50), -- 'hubspot' or 'salesforce'
                    api_key VARCHAR(255),
                    is_enabled BOOLEAN DEFAULT 0,
                    last_sync TIMESTAMP
                )
                """,
                # User Management
                f"""
                CREATE TABLE IF NOT EXISTS users (
                    id {id_type},
                    username VARCHAR(255) UNIQUE,
                    password_hash VARCHAR(255),
                    role VARCHAR(50) DEFAULT 'user', -- 'admin' or 'user'
                    full_name VARCHAR(255),
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
                """
            ]
            
            if config["type"] == "mysql":
                with conn.cursor() as cursor:
                    for q in queries:
                        cursor.execute(q)
            else:
                for q in queries:
                    conn.execute(q)
                conn.commit()
                
        console.print(f"[green]OK[/green] {config['type'].upper()} Database ready")

    @contextmanager
    def _conn(self):
        config = get_db_config()
        conn = None
        try:
            if config["type"] == "mysql":
                conn = pymysql.connect(
                    host=config["host"],
                    user=config["user"],
                    password=config["pass"],
                    database=config["name"],
                    cursorclass=pymysql.cursors.DictCursor,
                    autocommit=True
                )
            else:
                conn = sqlite3.connect(self.db_path)
            yield conn
        finally:
            if conn:
                try:
                    conn.close()
                except Exception as e:
                    console.print(f"[yellow]Warning: Could not close database connection - {e}[/yellow]")

    def get_available_account(self) -> dict | None:
        """Fetch the next available SMTP account for rotation (Round Robin)."""
        config = get_db_config()
        with self._conn() as conn:
            if config["type"] == "mysql":
                with conn.cursor() as cursor:
                    # Pick active account with least usage today, then oldest last_used
                    cursor.execute(
                        """
                        SELECT * FROM accounts 
                        WHERE is_active = 1 AND sent_today < daily_limit
                        ORDER BY last_used ASC, id ASC LIMIT 1
                        """
                    )
                    return cursor.fetchone()
            else:
                conn.row_factory = sqlite3.Row
                row = conn.execute(
                    """
                    SELECT * FROM accounts 
                    WHERE is_active = 1 AND sent_today < daily_limit
                    ORDER BY last_used ASC, id ASC LIMIT 1
                    """
                ).fetchone()
                return dict(row) if row else None

    def increment_sent_count(self, account_id: int):
        """Track usage of an email account and update timestamp."""
        now = datetime.now().isoformat()
        config = get_db_config()
        with self._conn() as conn:
            if config["type"] == "mysql":
                with conn.cursor() as cursor:
                    cursor.execute(
                        "UPDATE accounts SET sent_today = sent_today + 1, last_used = %s WHERE id = %s",
                        (now, account_id)
                    )
            else:
                conn.execute(
                    "UPDATE accounts SET sent_today = sent_today + 1, last_used = ? WHERE id = ?",
                    (now, account_id)
                )
                conn.commit()

    def reset_daily_counts(self):
        """Reset accounts' sent_today (should be run daily via CRON)."""
        config = get_db_config()
        with self._conn() as conn:
            if config["type"] == "mysql":
                with conn.cursor() as cursor:
                    cursor.execute("UPDATE accounts SET sent_today = 0")
            else:
                conn.execute("UPDATE accounts SET sent_today = 0")
                conn.commit()

    def add_smtp_account(self, data: dict) -> int:
        """Manually add an SMTP account for rotation."""
        config = get_db_config()
        try:
            with self._conn() as conn:
                if config["type"] == "mysql":
                    with conn.cursor() as cursor:
                        query = """
                        INSERT INTO accounts (email, password, smtp_host, smtp_port, sender_name, use_ssl, daily_limit)
                        VALUES (%s, %s, %s, %s, %s, %s, %s)
                        ON DUPLICATE KEY UPDATE
                            password = VALUES(password),
                            smtp_host = VALUES(smtp_host),
                            smtp_port = VALUES(smtp_port),
                            sender_name = VALUES(sender_name),
                            use_ssl = VALUES(use_ssl),
                            daily_limit = VALUES(daily_limit)
                        """
                        cursor.execute(query, (
                            data["email"], data["password"], data["smtp_host"], 
                            data["smtp_port"], data.get("sender_name", "Growtheder Team"),
                            1 if data.get("use_ssl", True) else 0, data.get("daily_limit", 50)
                        ))
                        return 1
                else:
                    conn.execute(
                        """
                        INSERT INTO accounts (email, password, smtp_host, smtp_port, sender_name, use_ssl, daily_limit)
                        VALUES (?, ?, ?, ?, ?, ?, ?)
                        ON CONFLICT(email) DO UPDATE SET
                            password = excluded.password,
                            smtp_host = excluded.smtp_host,
                            smtp_port = excluded.smtp_port,
                            sender_name = excluded.sender_name,
                            use_ssl = excluded.use_ssl,
                            daily_limit = excluded.daily_limit
                        """,
                        (
                            data["email"], data["password"], data["smtp_host"], 
                            data["smtp_port"], data.get("sender_name", "Growtheder Team"),
                            1 if data.get("use_ssl", True) else 0, data.get("daily_limit", 50)
                        )
                    )
                    conn.commit()
                    return 1
        except Exception as e:
            console.print(f"[red]X Error adding account: {e}[/red]")
            return -1

    def get_all_accounts(self) -> list[dict]:
        """Fetch all registered SMTP accounts."""
        config = get_db_config()
        with self._conn() as conn:
            if config["type"] == "mysql":
                with conn.cursor() as cursor:
                    cursor.execute("SELECT * FROM accounts")
                    return cursor.fetchall()
            else:
                conn.row_factory = sqlite3.Row
                rows = conn.execute("SELECT * FROM accounts").fetchall()
                return [dict(row) for row in rows]

    def delete_smtp_account(self, account_id: int):
        """Remove an SMTP account."""
        config = get_db_config()
        with self._conn() as conn:
            if config["type"] == "mysql":
                with conn.cursor() as cursor:
                    cursor.execute("DELETE FROM accounts WHERE id = %s", (account_id,))
            else:
                conn.execute("DELETE FROM accounts WHERE id = ?", (account_id,))
                conn.commit()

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
        status: str = "Pending",
        variant_id: str = "A",
        spam_score: float = 0.0
    ) -> int:
        """Add or update a prospect."""
        now = datetime.now().isoformat()
        seq_json = json.dumps(email_sequence) if email_sequence else None
        config = get_db_config()
        
        try:
            with self._conn() as conn:
                if config["type"] == "mysql":
                    with conn.cursor() as cursor:
                        query = """
                        INSERT INTO prospects
                        (name, email, company, website, industry, service,
                         sheet_row, email_sequence, status, variant_id, spam_score, created_at)
                        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                        ON DUPLICATE KEY UPDATE
                            name = VALUES(name),
                            company = VALUES(company),
                            website = VALUES(website),
                            industry = VALUES(industry),
                            service = VALUES(service),
                            sheet_row = VALUES(sheet_row),
                            email_sequence = COALESCE(VALUES(email_sequence), email_sequence),
                            status = CASE WHEN status = 'Pending' THEN VALUES(status) ELSE status END,
                            variant_id = VALUES(variant_id),
                            spam_score = VALUES(spam_score)
                        """
                        cursor.execute(query, (name, email, company, website, industry, service, sheet_row, seq_json, status, variant_id, spam_score, now))
                        conn.commit()
                        
                        cursor.execute("SELECT id FROM prospects WHERE email = %s", (email,))
                        res = cursor.fetchone()
                        return res['id'] if res else -1
                else:
                    cursor = conn.execute(
                        """
                        INSERT INTO prospects
                        (name, email, company, website, industry, service,
                         sheet_row, email_sequence, status, variant_id, spam_score, created_at)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        ON CONFLICT(email) DO UPDATE SET
                            name = excluded.name,
                            company = excluded.company,
                            website = excluded.website,
                            industry = excluded.industry,
                            service = excluded.service,
                            sheet_row = excluded.sheet_row,
                            email_sequence = COALESCE(excluded.email_sequence, prospects.email_sequence),
                            status = CASE WHEN prospects.status = 'Pending' THEN excluded.status ELSE prospects.status END,
                            variant_id = excluded.variant_id,
                            spam_score = excluded.spam_score
                        """,
                        (name, email, company, website, industry, service, sheet_row, seq_json, status, variant_id, spam_score, now),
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
        email = kwargs.get('email') or args[0]
        name = kwargs.get('person_name') or (args[1] if len(args) > 1 else "")
        company = kwargs.get('company_name') or (args[2] if len(args) > 2 else "")
        website = kwargs.get('website') or (args[3] if len(args) > 3 else "")
        industry = kwargs.get('industry') or (args[4] if len(args) > 4 else "")
        sheet_row = kwargs.get('sheet_row') or (args[5] if len(args) > 5 else 0)
        seq = kwargs.get('email_sequence') or (args[6] if len(args) > 6 else None)
        variant_id = kwargs.get('variant_id', 'A')
        spam_score = kwargs.get('spam_score', 0.0)
        
        return self.add_prospect(
            email=email, name=name, company=company, website=website, 
            industry=industry, sheet_row=sheet_row, email_sequence=seq,
            status="Sent", variant_id=variant_id, spam_score=spam_score
        )

    def get_due_followups(self) -> list[dict]:
        """Get all prospects that have follow-ups due."""
        config = get_db_config()
        with self._conn() as conn:
            if config["type"] == "mysql":
                with conn.cursor() as cursor:
                    cursor.execute(
                        "SELECT * FROM prospects WHERE status = 'Sent' AND followup_stage < 3"
                    )
                    return cursor.fetchall()
            else:
                conn.row_factory = sqlite3.Row
                rows = conn.execute(
                    "SELECT * FROM prospects WHERE status = 'Sent' AND followup_stage < 3"
                ).fetchall()
                return [dict(row) for row in rows]

    def advance_stage(self, prospect_id: int, success: bool, subject: str, error: str = ""):
        """Advance the follow-up stage for a prospect."""
        now = datetime.now().isoformat()
        config = get_db_config()

        with self._conn() as conn:
            if config["type"] == "mysql":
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
        config = get_db_config()
        with self._conn() as conn:
            if config["type"] == "mysql":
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
        config = get_db_config()
        with self._conn() as conn:
            if config["type"] == "mysql":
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
        config = get_db_config()
        with self._conn() as conn:
            if config["type"] == "mysql":
                with conn.cursor() as cursor:
                    cursor.execute("UPDATE prospects SET status = 'Replied', last_followup_date = %s WHERE id = %s", (now, prospect_id))
            else:
                conn.execute("UPDATE prospects SET status = 'Replied', last_followup_date = ? WHERE id = ?", (now, prospect_id))
                conn.commit()

    def delete_prospects(self, ids: list[int]):
        """Bulk delete prospects."""
        if not ids: return
        config = get_db_config()
        placeholders = ",".join(["%s" if config["type"] == "mysql" else "?"] * len(ids))
        with self._conn() as conn:
            if config["type"] == "mysql":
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
            config = get_db_config()
            with self._conn() as conn:
                if config["type"] == "mysql":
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
        config = get_db_config()
        query = "SELECT * FROM prospects WHERE 1=1"
        params = []
        
        if search:
            if config["type"] == "mysql":
                query += " AND (name LIKE %s OR email LIKE %s OR company LIKE %s)"
            else:
                query += " AND (name LIKE ? OR email LIKE ? OR company LIKE ?)"
            search_param = f"%{search}%"
            params.extend([search_param, search_param, search_param])
            
        if status:
            query += " AND status = " + ("%s" if config["type"] == "mysql" else "?")
            params.append(status)
            
        query += " ORDER BY created_at DESC"
        
        with self._conn() as conn:
            if config["type"] == "mysql":
                with conn.cursor() as cursor:
                    cursor.execute(query, params)
                    return cursor.fetchall()
            else:
                conn.row_factory = sqlite3.Row
                rows = conn.execute(query, params).fetchall()
                return [dict(row) for row in rows]

    # --- Sequence / Template Management ---

    def create_sequence(self, name: str) -> int:
        """Create a new campaign sequence."""
        config = get_db_config()
        with self._conn() as conn:
            if config["type"] == "mysql":
                with conn.cursor() as cursor:
                    cursor.execute("INSERT INTO sequences (name) VALUES (%s)", (name,))
                    return cursor.lastrowid
            else:
                cursor = conn.execute("INSERT INTO sequences (name) VALUES (?)", (name,))
                conn.commit()
                return cursor.lastrowid

    def get_sequences(self) -> list[dict]:
        """Fetch all sequences."""
        config = get_db_config()
        with self._conn() as conn:
            if config["type"] == "mysql":
                with conn.cursor() as cursor:
                    cursor.execute("SELECT * FROM sequences")
                    return cursor.fetchall()
            else:
                conn.row_factory = sqlite3.Row
                rows = conn.execute("SELECT * FROM sequences").fetchall()
                return [dict(row) for row in rows]

    def add_template(self, sequence_id: int, stage: int, subject: str, body: str, delay_days: int = 3):
        """Add a template to a sequence."""
        config = get_db_config()
        with self._conn() as conn:
            if config["type"] == "mysql":
                with conn.cursor() as cursor:
                    cursor.execute(
                        "INSERT INTO templates (sequence_id, stage, subject, body, delay_days) VALUES (%s, %s, %s, %s, %s)",
                        (sequence_id, stage, subject, body, delay_days)
                    )
            else:
                conn.execute(
                    "INSERT INTO templates (sequence_id, stage, subject, body, delay_days) VALUES (?, ?, ?, ?, ?)",
                    (sequence_id, stage, subject, body, delay_days)
                )
                conn.commit()

    def get_templates(self, sequence_id: int) -> list[dict]:
        """Fetch all templates for a sequence."""
        config = get_db_config()
        with self._conn() as conn:
            if config["type"] == "mysql":
                with conn.cursor() as cursor:
                    cursor.execute("SELECT * FROM templates WHERE sequence_id = %s ORDER BY stage ASC", (sequence_id,))
                    return cursor.fetchall()
            else:
                conn.row_factory = sqlite3.Row
                rows = conn.execute("SELECT * FROM templates WHERE sequence_id = ? ORDER BY stage ASC", (sequence_id,)).fetchall()
                return [dict(row) for row in rows]

    # --- User Management ---

    def create_user(self, username: str, password_hash: str, role: str = "user", full_name: str = "") -> int:
        """Register a new user."""
        config = get_db_config()
        with self._conn() as conn:
            if config["type"] == "mysql":
                with conn.cursor() as cursor:
                    cursor.execute(
                        "INSERT INTO users (username, password_hash, role, full_name) VALUES (%s, %s, %s, %s)",
                        (username, password_hash, role, full_name)
                    )
                    return cursor.lastrowid
            else:
                cursor = conn.execute(
                    "INSERT INTO users (username, password_hash, role, full_name) VALUES (?, ?, ?, ?)",
                    (username, password_hash, role, full_name)
                )
                conn.commit()
                return cursor.lastrowid

    def get_user_by_username(self, username: str) -> dict | None:
        """Find a user record."""
        config = get_db_config()
        with self._conn() as conn:
            if config["type"] == "mysql":
                with conn.cursor() as cursor:
                    cursor.execute("SELECT * FROM users WHERE username = %s", (username,))
                    return cursor.fetchone()
            else:
                conn.row_factory = sqlite3.Row
                row = conn.execute("SELECT * FROM users WHERE username = ?", (username,)).fetchone()
                return dict(row) if row else None

    def get_all_users(self) -> list[dict]:
        """Fetch all registered users."""
        config = get_db_config()
        with self._conn() as conn:
            if config["type"] == "mysql":
                with conn.cursor() as cursor:
                    cursor.execute("SELECT id, username, role, full_name, created_at FROM users")
                    return cursor.fetchall()
            else:
                conn.row_factory = sqlite3.Row
                rows = conn.execute("SELECT id, username, role, full_name, created_at FROM users").fetchall()
                return [dict(row) for row in rows]
