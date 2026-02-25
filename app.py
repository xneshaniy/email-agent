import os
import asyncio
from datetime import datetime
from typing import List, Optional
from fastapi import FastAPI, HTTPException, BackgroundTasks, File, UploadFile, Depends, Response, Request, Body
from fastapi.staticfiles import StaticFiles
from fastapi.responses import JSONResponse, StreamingResponse, RedirectResponse
from pydantic import BaseModel
import json
import secrets
import hashlib
import time
from fastapi.security import OAuth2PasswordBearer, OAuth2PasswordRequestForm

from config.settings import (
    SMTP_HOST, SMTP_PORT, SMTP_EMAIL, SMTP_PASSWORD, SMTP_USE_SSL,
    SENDER_NAME, OPENAI_API_KEY, SEARCHAPI_API_KEY, GOOGLE_SHEET_ID,
    DASHBOARD_USERNAME, DASHBOARD_PASSWORD,
    DELAY_BETWEEN_EMAILS, FOLLOWUP_DAYS, HTML_SIGNATURE, validate,
    SMTP_HOST as S_HOST # Renaming to avoid conflict if any, but let's just use what's there
)
import sqlite3
from modules.file_reader import FileReaderClient
from modules.scheduler import Scheduler
from modules.sender import EmailSender
from modules.researcher import scrape_website, analyze_company, search_company
from modules.email_generator import generate_email_sequence
from modules.sync_service import run_sync_scheduler
from modules.logger import Logger

app = FastAPI(title="Growtheder AI Outreach Dashboard")

# In-memory session store (simple for local use)
ACTIVE_SESSIONS = {}

# Security Helpers
def hash_password(password: str) -> str:
    salt = secrets.token_hex(16)
    hash_obj = hashlib.pbkdf2_hmac('sha256', password.encode(), salt.encode(), 100000)
    return f"{salt}${hash_obj.hex()}"

def verify_password(password: str, stored_hash: str) -> bool:
    try:
        salt, h = stored_hash.split('$')
        hash_obj = hashlib.pbkdf2_hmac('sha256', password.encode(), salt.encode(), 100000)
        return hash_obj.hex() == h
    except:
        return False

def get_current_user(request: Request):
    # Authentication removed, return a default admin user
    return {"username": "admin", "role": "admin"}

# Mount static files
static_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "static")
if not os.path.exists(static_dir):
    os.makedirs(static_dir)
app.mount("/static", StaticFiles(directory=static_dir), name="static")

@app.on_event("startup")
async def startup_event():
    # Start the Google Sheets sync scheduler in the background
    asyncio.create_task(run_sync_scheduler(interval_minutes=5))
    await add_log("System startup: Google Sheets sync active (5m interval)", "info")

# In-memory log buffer for streaming to UI
log_queues: List[asyncio.Queue] = []
persistent_logger = Logger()

async def add_log(message: str, type: str = "info"):
    log_data = {"message": message, "type": type, "timestamp": str(asyncio.get_event_loop().time())}
    # Log to disk
    persistent_logger.log(message, level=type.upper())
    # Stream to UI
    for q in log_queues:
        await q.put(log_data)

class Prospect(BaseModel):
    name: str
    email: str
    company: str
    website: str
    industry: str
    status: str

class LoginRequest(BaseModel):
    username: str
    password: str

class Sequence(BaseModel):
    name: str

class Template(BaseModel):
    stage: int
    subject: str
    body: str
    delay_days: int = 3

class CRMSettings(BaseModel):
    crm_type: str
    api_key: str
    is_enabled: bool

class UserCreate(BaseModel):
    username: str
    password: str
    role: str = "user"
    full_name: str = ""

class SMTPAccount(BaseModel):
    email: str
    password: str
    smtp_host: str
    smtp_port: int
    sender_name: str = "Growtheder Team"
    use_ssl: bool = True
    daily_limit: int = 50

class CustomMessage(BaseModel):
    subject: str
    body: str

class UserResponse(BaseModel):
    id: int
    username: str
    role: str
    full_name: Optional[str]
    created_at: str

@app.get("/")
async def read_index(request: Request):
    return StreamingResponse(open(os.path.join(static_dir, "index.html"), "rb"), media_type="text/html")



@app.get("/api/stats")
async def get_stats(user: str = Depends(get_current_user)):
    try:
        scheduler = Scheduler(followup_days=FOLLOWUP_DAYS)
        return scheduler.get_stats()
    except Exception as e:
        return {"error": str(e)}

@app.get("/api/prospects")
async def get_prospects(search: str = "", status: str = "", user: str = Depends(get_current_user)):
    try:
        scheduler = Scheduler()
        return scheduler.get_all_prospects(search=search, status=status)
    except Exception as e:
        return {"error": str(e)}

@app.post("/api/prospects/add")
async def add_manual_prospect(data: Prospect, user: str = Depends(get_current_user)):
    try:
        scheduler = Scheduler()
        res = scheduler.add_prospect(
            email=data.email,
            name=data.name,
            company=data.company,
            website=data.website,
            industry=data.industry,
            status=data.status
        )
        if res != -1:
            await add_log(f"Manually added prospect: {data.email}", "success")
            return {"message": "Prospect added", "id": res}
        raise HTTPException(status_code=400, detail="Failed to add prospect")
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.patch("/api/prospects/{prospect_id}")
async def update_prospect(prospect_id: int, data: dict, user: str = Depends(get_current_user)):
    try:
        scheduler = Scheduler()
        db_type = os.getenv("DB_TYPE", "sqlite").lower()
        with scheduler._conn() as conn:
            if db_type == "mysql":
                with conn.cursor() as cursor:
                    if "status" in data:
                        cursor.execute("UPDATE prospects SET status = %s WHERE id = %s", (data["status"], prospect_id))
                    if "name" in data:
                        cursor.execute("UPDATE prospects SET name = %s WHERE id = %s", (data["name"], prospect_id))
            else:
                if "status" in data:
                    conn.execute("UPDATE prospects SET status = ? WHERE id = ?", (data["status"], prospect_id))
                if "name" in data:
                    conn.execute("UPDATE prospects SET name = ? WHERE id = ?", (data["name"], prospect_id))
                conn.commit()
        return {"message": "Updated"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.delete("/api/prospects")
async def delete_prospects(ids: List[int] = Body(...), user: str = Depends(get_current_user)):
    try:
        if not ids:
            return {"message": "No IDs provided"}
        scheduler = Scheduler()
        scheduler.delete_prospects(ids)
        await add_log(f"Bulk deleted {len(ids)} prospects", "warning")
        return {"message": f"Deleted {len(ids)} prospects"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/api/prospects/export")
async def export_prospects(user: str = Depends(get_current_user)):
    try:
        scheduler = Scheduler()
        prospects = scheduler.get_all_prospects()
        import csv
        import io
        
        output = io.StringIO()
        writer = csv.DictWriter(output, fieldnames=prospects[0].keys() if prospects else [])
        writer.writeheader()
        writer.writerows(prospects)
        
        return Response(
            content=output.getvalue(),
            media_type="text/csv",
            headers={"Content-Disposition": f"attachment; filename=prospects_export_{datetime.now().strftime('%Y%m%d')}.csv"}
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/api/campaigns/send-followup")
async def send_manual_followup(prospect_id: int, stage: int, user: str = Depends(get_current_user)):
    try:
        scheduler = Scheduler()
        prospect = None
        db_type = os.getenv("DB_TYPE", "sqlite").lower()
        with scheduler._conn() as conn:
            if db_type == "mysql":
                with conn.cursor() as cursor:
                    cursor.execute("SELECT * FROM prospects WHERE id = %s", (prospect_id,))
                    prospect = cursor.fetchone()
            else:
                conn.row_factory = sqlite3.Row
                row = conn.execute("SELECT * FROM prospects WHERE id = ?", (prospect_id,)).fetchone()
                if row:
                    prospect = dict(row)
        
        if not prospect:
            raise HTTPException(status_code=404, detail="Prospect not found")
            
        followup = scheduler.get_email_for_stage(prospect, stage)
        if not followup:
            raise HTTPException(status_code=400, detail=f"No email template for stage {stage}")
            
        sender = EmailSender(
            smtp_host=SMTP_HOST, smtp_port=SMTP_PORT, 
            email=SMTP_EMAIL, password=SMTP_PASSWORD,
            sender_name=SENDER_NAME, use_ssl=SMTP_USE_SSL,
            signature=HTML_SIGNATURE
        )
        
        with sender:
            success = sender.send_email(
                to_email=prospect["email"],
                to_name=prospect["name"],
                subject=followup["subject"],
                body=followup["body"],
                tracking_id=f"{prospect_id}_{stage}"
            )
            
            scheduler.advance_stage(prospect_id, success, followup["subject"])
            
            if success:
                await add_log(f"Manual follow-up (Stage {stage}) sent to {prospect['email']}", "success")
                return {"message": "Email sent"}
            else:
                await add_log(f"Failed to send follow-up to {prospect['email']}", "error")
                return {"message": "Failed to send"}
                
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/api/files")
async def list_files(user: str = Depends(get_current_user)):
    try:
        client = FileReaderClient()
        return {"files": client.files}
    except Exception as e:
        return {"error": str(e)}

@app.get("/api/logs")
async def stream_logs():
    async def log_generator():
        q = asyncio.Queue()
        log_queues.append(q)
        try:
            while True:
                log = await q.get()
                yield f"data: {json.dumps(log)}\n\n"
        finally:
            log_queues.remove(q)
    return StreamingResponse(log_generator(), media_type="text/event-stream")

# --- SMTP Account API ---
@app.get("/api/accounts")
async def list_accounts(user: dict = Depends(get_current_user)):
    if user["role"] != "admin":
        raise HTTPException(status_code=403, detail="Forbidden")
    try:
        scheduler = Scheduler()
        return scheduler.get_all_accounts()
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/api/accounts")
async def add_account(data: SMTPAccount, user: dict = Depends(get_current_user)):
    if user["role"] != "admin":
        raise HTTPException(status_code=403, detail="Forbidden")
    try:
        scheduler = Scheduler()
        res = scheduler.add_smtp_account(data.dict())
        return {"message": "Account saved successfully"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.delete("/api/accounts/{account_id}")
async def delete_account(account_id: int, user: dict = Depends(get_current_user)):
    if user["role"] != "admin":
        raise HTTPException(status_code=403, detail="Forbidden")
    try:
        scheduler = Scheduler()
        scheduler.delete_smtp_account(account_id)
        return {"message": "Account deleted"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

# --- Message Center API ---
@app.get("/api/prospects/{prospect_id}/messages")
async def get_messages(prospect_id: int, user: dict = Depends(get_current_user)):
    try:
        scheduler = Scheduler()
        db_type = os.getenv("DB_TYPE", "sqlite").lower()
        with scheduler._conn() as conn:
            if db_type == "mysql":
                with conn.cursor() as cursor:
                    cursor.execute("SELECT * FROM send_log WHERE campaign_id = %s ORDER BY sent_at ASC", (prospect_id,))
                    return cursor.fetchall()
            else:
                conn.row_factory = sqlite3.Row
                rows = conn.execute("SELECT * FROM send_log WHERE campaign_id = ? ORDER BY sent_at ASC", (prospect_id,)).fetchall()
                return [dict(row) for row in rows]
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/api/prospects/{prospect_id}/send")
async def send_custom_message(prospect_id: int, msg: CustomMessage, user: dict = Depends(get_current_user)):
    try:
        scheduler = Scheduler()
        # Find prospect
        prospect = None
        db_type = os.getenv("DB_TYPE", "sqlite").lower()
        with scheduler._conn() as conn:
            if db_type == "mysql":
                with conn.cursor() as cursor:
                    cursor.execute("SELECT * FROM prospects WHERE id = %s", (prospect_id,))
                    prospect = cursor.fetchone()
            else:
                conn.row_factory = sqlite3.Row
                row = conn.execute("SELECT * FROM prospects WHERE id = ?", (prospect_id,)).fetchone()
                if row: prospect = dict(row)

        if not prospect:
            raise HTTPException(status_code=404, detail="Prospect not found")

        # Pick an account
        account = scheduler.get_available_account()
        if not account:
            # Fallback to .env
            sender_config = {
                "smtp_host": SMTP_HOST,
                "smtp_port": SMTP_PORT,
                "email": SMTP_EMAIL,
                "password": SMTP_PASSWORD,
                "sender_name": SENDER_NAME,
                "use_ssl": SMTP_USE_SSL
            }
        else:
            sender_config = {
                "smtp_host": account["smtp_host"],
                "smtp_port": account["smtp_port"],
                "email": account["email"],
                "password": account["password"],
                "sender_name": account["sender_name"],
                "use_ssl": bool(account["use_ssl"])
            }

        sender = EmailSender(**sender_config, signature=HTML_SIGNATURE)
        with sender:
            success, error = sender.send_email(
                to_email=prospect["email"],
                to_name=prospect["name"],
                subject=msg.subject,
                body=msg.body
            )
            
            if success:
                # Log the custom message (Stage 99 indicates manual/custom)
                with scheduler._conn() as conn:
                    if db_type == "mysql":
                        with conn.cursor() as cursor:
                            cursor.execute(
                                "INSERT INTO send_log (campaign_id, stage, subject, success) VALUES (%s, %s, %s, %s)",
                                (prospect_id, 99, msg.subject, 1)
                            )
                    else:
                        conn.execute(
                            "INSERT INTO send_log (campaign_id, stage, subject, success) VALUES (?, ?, ?, ?)",
                            (prospect_id, 99, msg.subject, 1)
                        )
                        conn.commit()
                
                if account:
                    scheduler.increment_sent_count(account["id"])
                
                await add_log(f"Custom message sent to {prospect['email']}", "success")
                return {"message": "Message sent"}
            else:
                raise HTTPException(status_code=500, detail=f"Failed to send: {error}")

    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/api/logs/history")
async def get_log_history(user: str = Depends(get_current_user)):
    return {"logs": persistent_logger.get_logs()}

async def run_automation(dry_run: bool = False):
    await add_log(f"🚀 Starting outreach pipeline {'(DRY RUN)' if dry_run else ''}...", "start")
    
    try:
        validate()
        data_client = FileReaderClient()
        prospects = data_client.read_all_prospects()
        
        if not prospects:
            await add_log("No new prospects found.", "warning")
            return

        scheduler = Scheduler(followup_days=FOLLOWUP_DAYS)
        # Pick an account or fallback to .env
        account = scheduler.get_available_account()
        if account:
            await add_log(f"Using SMTP Account: {account['email']}", "info")
            sender = EmailSender(
                smtp_host=account["smtp_host"],
                smtp_port=account["smtp_port"],
                email=account["email"],
                password=account["password"],
                sender_name=account["sender_name"],
                use_ssl=bool(account["use_ssl"]),
                signature=HTML_SIGNATURE,
            )
        else:
            await add_log("Using default SMTP Account from .env", "info")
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
            await add_log("Failed to connect to SMTP server.", "error")
            return

        async def process_prospect(prospect, semaphore):
            async with semaphore:
                # Local ref to sender for this prospect (not strictly parallel safe if sharing connection, 
                # but run_automation creates one sender and shares it. Let's stick to the existing pattern 
                # but we'll need to re-handle rotation IF we want per-prospect rotation in high volume.
                # For now, it rotates per BATCH/RUN.)
                name = prospect.get("Person Name", "Unknown")
                company = prospect.get("Company Name", "Unknown")
                email = prospect.get("Email", "")
                website = prospect.get("Website", "")

                await add_log(f"Processing {name} @ {company}...", "info")

                # Skip if already in scheduler
                if scheduler.get_campaign_by_email(email):
                    await add_log(f"Skipping {email} (already in campaign)", "warning")
                    return

                # Research & Analysis
                try:
                    # Search website if missing
                    search_data = None
                    if SEARCHAPI_API_KEY and not website:
                        search_data = await asyncio.to_thread(search_company, f"{company} official website", SEARCHAPI_API_KEY)
                        if search_data.get("found_website"):
                            website = search_data["found_website"]
                    
                    # Scrape and Analyze
                    website_data = await asyncio.to_thread(scrape_website, website) if website else {}
                    analysis = await asyncio.to_thread(analyze_company, prospect, website_data, OPENAI_API_KEY, search_data=search_data)
                    
                    # Generate email
                    email_sequence = await asyncio.to_thread(generate_email_sequence, prospect, analysis, OPENAI_API_KEY)
                except Exception as e:
                    await add_log(f"Process failed for {name}: {str(e)}", "error")
                    return

                if not email_sequence or not email_sequence.get("initial"):
                    await add_log(f"Failed to generate email for {name}", "error")
                    return

                # Create campaign record
                campaign_id = scheduler.add_campaign(
                    email=email,
                    person_name=name,
                    company_name=company,
                    website=website,
                    industry=prospect.get("Industry", ""),
                    sheet_row=prospect.get("_row_number", 0),
                    email_sequence=email_sequence,
                )

                if campaign_id == -1:
                    existing = scheduler.get_campaign_by_email(email)
                    if existing:
                        campaign_id = existing["id"]
                    else:
                        return

                # Send email
                tracking_id = f"{campaign_id}_1"
                subject = email_sequence["initial"]["subject"]
                
                if dry_run:
                    await add_log(f"[DRY RUN] Would send email to {name}", "info")
                    success, error = True, ""
                else:
                    success, error = await asyncio.to_thread(
                        sender.send_email,
                        to_email=email,
                        to_name=name,
                        subject=subject,
                        body=email_sequence["initial"]["body"],
                        tracking_id=tracking_id
                    )

                # Update statuses
                if success:
                    await add_log(f"{'[DRY RUN] ' if dry_run else ''}Email sent to {name}!", "success")
                    if not dry_run:
                        scheduler.advance_stage(campaign_id, success, subject, error=error)
                        if account:
                            scheduler.increment_sent_count(account["id"])
                        
                        data_client.update_status(
                            filename=prospect.get('_source_file', 'prospects.csv'),
                            row_number=prospect["_row_number"], 
                            status="Sent"
                        )
                        
                        # CRM Sync
                        try:
                            with scheduler._conn() as conn:
                                db_type = os.getenv("DB_TYPE", "sqlite").lower()
                                if db_type == "mysql":
                                    with conn.cursor() as cursor:
                                        cursor.execute("SELECT * FROM crm_settings WHERE is_enabled = 1 LIMIT 1")
                                        crm = cursor.fetchone()
                                else:
                                    conn.row_factory = sqlite3.Row
                                    crm = conn.execute("SELECT * FROM crm_settings WHERE is_enabled = 1 LIMIT 1").fetchone()
                                
                                if crm:
                                    from modules.crm_integration import get_crm_client
                                    crm_client = get_crm_client(crm["crm_type"], crm["api_key"])
                                    if crm_client:
                                        await asyncio.to_thread(crm_client.sync_prospect, {"email": email, "name": name, "company": company, "status": "Sent"})
                        except Exception as e:
                            await add_log(f"CRM Sync failed for {name}: {str(e)}", "error")
                else:
                    await add_log(f"Failed to send email to {name}: {error}", "error")

        # Start processing in parallel (batch size of 3)
        semaphore = asyncio.Semaphore(3)
        tasks = [process_prospect(p, semaphore) for p in prospects]
        await asyncio.gather(*tasks)
        
        sender.disconnect()
        await add_log("✅ Pipeline completed.", "finish")

    except Exception as e:
        await add_log(f"Error during automation: {str(e)}", "error")

# --- Sequence & Template API ---
@app.get("/api/sequences")
async def get_sequences(user: str = Depends(get_current_user)):
    try:
        scheduler = Scheduler()
        return scheduler.get_sequences()
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/api/sequences")
async def create_new_sequence(data: Sequence, user: str = Depends(get_current_user)):
    try:
        scheduler = Scheduler()
        res = scheduler.create_sequence(data.name)
        return {"id": res, "message": "Sequence created"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/api/sequences/{sequence_id}/templates")
async def get_sequence_templates(sequence_id: int, user: str = Depends(get_current_user)):
    try:
        scheduler = Scheduler()
        return scheduler.get_templates(sequence_id)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/api/sequences/{sequence_id}/templates")
async def add_sequence_template(sequence_id: int, data: Template, user: str = Depends(get_current_user)):
    try:
        scheduler = Scheduler()
        scheduler.add_template(
            sequence_id=sequence_id,
            stage=data.stage,
            subject=data.subject,
            body=data.body,
            delay_days=data.delay_days
        )
        return {"message": "Template added"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

# --- CRM API ---
@app.get("/api/crm/settings")
async def get_crm_settings(user: str = Depends(get_current_user)):
    try:
        scheduler = Scheduler()
        with scheduler._conn() as conn:
            db_type = os.getenv("DB_TYPE", "sqlite").lower()
            if db_type == "mysql":
                with conn.cursor() as cursor:
                    cursor.execute("SELECT * FROM crm_settings LIMIT 1")
                    return cursor.fetchone() or {}
            else:
                conn.row_factory = sqlite3.Row
                res = conn.execute("SELECT * FROM crm_settings LIMIT 1").fetchone()
                return dict(res) if res else {}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/api/crm/settings")
async def save_crm_settings(data: CRMSettings, user: str = Depends(get_current_user)):
    try:
        scheduler = Scheduler()
        with scheduler._conn() as conn:
            db_type = os.getenv("DB_TYPE", "sqlite").lower()
            if db_type == "mysql":
                with conn.cursor() as cursor:
                    cursor.execute(
                        """
                        INSERT INTO crm_settings (crm_type, api_key, is_enabled) 
                        VALUES (%s, %s, %s)
                        ON DUPLICATE KEY UPDATE crm_type=VALUES(crm_type), api_key=VALUES(api_key), is_enabled=VALUES(is_enabled)
                        """,
                        (data.crm_type, data.api_key, 1 if data.is_enabled else 0)
                    )
            else:
                conn.execute(
                    """
                    INSERT INTO crm_settings (crm_type, api_key, is_enabled) 
                    VALUES (?, ?, ?)
                    ON CONFLICT(id) DO UPDATE SET crm_type=excluded.crm_type, api_key=excluded.api_key, is_enabled=excluded.is_enabled
                    """,
                    (data.crm_type, data.api_key, 1 if data.is_enabled else 0)
                )
                conn.commit()
        return {"message": "CRM settings saved"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

# --- User Management API ---
@app.get("/api/users")
async def list_users(user: dict = Depends(get_current_user)):
    if user["role"] != "admin":
        raise HTTPException(status_code=403, detail="Forbidden")
    try:
        scheduler = Scheduler()
        return scheduler.get_all_users()
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/api/users")
async def create_user(data: UserCreate, user: dict = Depends(get_current_user)):
    if user["role"] != "admin":
        raise HTTPException(status_code=403, detail="Forbidden")
    try:
        scheduler = Scheduler()
        # Check if user exists
        if scheduler.get_user_by_username(data.username):
            raise HTTPException(status_code=400, detail="Username already exists")
        
        pwd_hash = hash_password(data.password)
        user_id = scheduler.create_user(
            username=data.username,
            password_hash=pwd_hash,
            role=data.role,
            full_name=data.full_name
        )
        return {"id": user_id, "message": "User created successfully"}
    except HTTPException as he:
        raise he
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

# --- Analytics API ---
@app.get("/api/analytics")
async def get_analytics(user: dict = Depends(get_current_user)):
    try:
        scheduler = Scheduler()
        with scheduler._conn() as conn:
            db_type = os.getenv("DB_TYPE", "sqlite").lower()
            if db_type == "mysql":
                with conn.cursor() as cursor:
                    # Performance by Variant
                    cursor.execute("""
                        SELECT variant_id, 
                               COUNT(*) as total,
                               SUM(CASE WHEN status = 'Replied' THEN 1 ELSE 0 END) as replies
                        FROM prospects 
                        GROUP BY variant_id
                    """)
                    variants = cursor.fetchall()
                    
                    # Daily Activity (Last 7 days)
                    cursor.execute("""
                        SELECT DATE(created_at) as date, COUNT(*) as sent
                        FROM prospects
                        WHERE created_at >= DATE_SUB(NOW(), INTERVAL 7 DAY)
                        GROUP BY DATE(created_at)
                        ORDER BY date ASC
                    """)
                    daily = cursor.fetchall()
            else:
                conn.row_factory = sqlite3.Row
                # Performance by Variant
                variants_raw = conn.execute("""
                    SELECT variant_id, 
                           COUNT(*) as total,
                           SUM(CASE WHEN status = 'Replied' THEN 1 ELSE 0 END) as replies
                    FROM prospects 
                    GROUP BY variant_id
                """).fetchall()
                variants = [dict(r) for r in variants_raw]
                
                # Daily Activity (Last 7 days)
                daily_raw = conn.execute("""
                    SELECT date(created_at) as date, COUNT(*) as sent
                    FROM prospects
                    WHERE created_at >= date('now', '-7 days')
                    GROUP BY date(created_at)
                    ORDER BY date ASC
                """).fetchall()
                daily = [dict(r) for r in daily_raw]

        return {
            "variants": variants,
            "daily": daily
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/api/me")
async def get_me(user: dict = Depends(get_current_user)):
    return user

@app.post("/api/run")
async def start_run(background_tasks: BackgroundTasks, dry_run: bool = False, user: str = Depends(get_current_user)):
    background_tasks.add_task(run_automation, dry_run=dry_run)
    return {"message": f"Automation started in background {'(Dry Run)' if dry_run else ''}"}

@app.get("/t/{tracking_id}.png")
async def track_email(tracking_id: str, request: Request):
    """Tracking pixel endpoint."""
    from modules.scheduler import Scheduler
    client_ip = request.client.host if request.client else "unknown"
    user_agent = request.headers.get("user-agent", "unknown")
    
    scheduler = Scheduler()
    scheduler.log_open(tracking_id, ip=client_ip, user_agent=user_agent)
    
    # 1x1 transparent PNG
    pixel_data = (
        b'\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x06\x00\x00\x00\x1f\x15\xc4\x89'
        b'\x00\x00\x00\nIDATx\x9cc\x00\x01\x00\x00\x05\x00\x01\r\n\x2e\xe4\x00\x00\x00\x00IEND\xaeB`\x82'
    )
    return Response(content=pixel_data, media_type="image/png")

# Optional WSGI app wrapper if standard ASGI app causes Vercel issues
from a2wsgi import ASGIMiddleware
wsgi_app = ASGIMiddleware(app)

@app.post("/api/upload")
async def upload_file(file: UploadFile = File(...), user: str = Depends(get_current_user)):
    if not file.filename:
        raise HTTPException(status_code=400, detail="No file selected")
    
    # Validate extension
    ext = os.path.splitext(file.filename)[1].lower()
    if ext not in ['.csv', '.xlsx', '.xls']:
        raise HTTPException(status_code=400, detail="Only CSV and Excel files are allowed")
    
    # Save file to data directory
    data_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")
    if not os.path.exists(data_dir):
        os.makedirs(data_dir)
        
    save_path = os.path.join(data_dir, file.filename)
    
    try:
        content = await file.read()
        with open(save_path, "wb") as f:
            f.write(content)
        
        await add_log(f"Successfully uploaded: {file.filename}", "success")
        return {"message": f"Successfully uploaded {file.filename}"}
    except Exception as e:
        await add_log(f"Upload failed: {str(e)}", "error")
        raise HTTPException(status_code=500, detail=f"Failed to save file: {str(e)}")
