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
ACTIVE_SESSIONS = set()

def get_current_user(request: Request):
    session_id = request.cookies.get("session_id")
    if not session_id or session_id not in ACTIVE_SESSIONS:
        raise HTTPException(status_code=401, detail="Unauthorized")
    return DASHBOARD_USERNAME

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

@app.get("/")
async def read_index(request: Request):
    session_id = request.cookies.get("session_id")
    if not session_id or session_id not in ACTIVE_SESSIONS:
        return RedirectResponse(url="/login")
    return StreamingResponse(open(os.path.join(static_dir, "index.html"), "rb"), media_type="text/html")

@app.get("/login")
async def read_login():
    return StreamingResponse(open(os.path.join(static_dir, "login.html"), "rb"), media_type="text/html")

@app.post("/api/login")
async def login(data: LoginRequest, response: Response):
    if data.username == DASHBOARD_USERNAME and data.password == DASHBOARD_PASSWORD:
        session_id = secrets.token_hex(32)
        ACTIVE_SESSIONS.add(session_id)
        response.set_cookie(key="session_id", value=session_id, httponly=True, samesite="lax")
        return {"message": "Success"}
    raise HTTPException(status_code=401, detail="Invalid credentials")

@app.post("/api/logout")
async def logout(request: Request, response: Response):
    session_id = request.cookies.get("session_id")
    if session_id in ACTIVE_SESSIONS:
        ACTIVE_SESSIONS.remove(session_id)
    response.delete_cookie("session_id")
    return {"message": "Logged out"}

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

        for i, prospect in enumerate(prospects, 1):
            name = prospect.get("Person Name", "Unknown")
            company = prospect.get("Company Name", "Unknown")
            email = prospect.get("Email", "")
            website = prospect.get("Website", "")

            await add_log(f"Processing {name} @ {company}...", "info")

            # Skip if already in scheduler
            if scheduler.get_campaign_by_email(email):
                await add_log(f"Skipping {email} (already in campaign)", "warning")
                continue

            # Research
            if SEARCHAPI_API_KEY and not website:
                await add_log(f"Searching for {company} website...", "info")
                search_data = search_company(f"{company} official website", SEARCHAPI_API_KEY)
                if search_data.get("found_website"):
                    website = search_data["found_website"]
                    await add_log(f"Found website: {website}", "success")
            else:
                search_data = None

            await add_log(f"Analyzing {company}...", "info")
            website_data = scrape_website(website) if website else {}
            analysis = analyze_company(prospect, website_data, OPENAI_API_KEY, search_data=search_data)

            await add_log("Generating email...", "info")
            email_sequence = generate_email_sequence(prospect, analysis, OPENAI_API_KEY)

            if not email_sequence or not email_sequence.get("initial"):
                await add_log(f"Failed to generate email for {name}", "error")
                continue

            # Create campaign record first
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
                # If already exists, try to get existing campaign_id
                existing = scheduler.get_campaign_by_email(email)
                if existing:
                    campaign_id = existing["id"]
                else:
                    await add_log(f"Skipping {email} (campaign creation failed)", "warning")
                    continue

            # Send with tracking (Initial email is stage 1 in our system)
            tracking_id = f"{campaign_id}_1"
            subject = email_sequence["initial"]["subject"]
            
            if dry_run:
                await add_log(f"[DRY RUN] Would send email to {name}", "info")
                success, error = True, ""
            else:
                success, error = sender.send_email(
                    to_email=email,
                    to_name=name,
                    subject=subject,
                    body=email_sequence["initial"]["body"],
                    tracking_id=tracking_id
                )

            # Advance stage and log result
            if not dry_run:
                scheduler.advance_stage(prospect_id, success, subject, error=error)

            if success:
                await add_log(f"{'[DRY RUN] ' if dry_run else ''}Email sent to {name}!", "success")
                if not dry_run:
                    data_client.update_status(
                        filename=prospect.get('_source_file', 'prospects.csv'),
                        row_number=prospect["_row_number"], 
                        status="Sent"
                    )
            else:
                await add_log(f"Failed to send email to {name}: {error}", "error")

            if i < len(prospects):
                await add_log(f"Waiting {DELAY_BETWEEN_EMAILS}s...", "info")
                await asyncio.sleep(DELAY_BETWEEN_EMAILS)

        sender.disconnect()
        await add_log("✅ Pipeline completed.", "finish")

    except Exception as e:
        await add_log(f"Error during automation: {str(e)}", "error")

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
