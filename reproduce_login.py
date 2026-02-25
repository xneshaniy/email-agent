
import os
import hashlib
import sqlite3
import secrets
from pathlib import Path
from dotenv import load_dotenv

# Mock Logger
class MockLogger:
    def log(self, msg, level="INFO"):
        print(f"[{level}] {msg}")

# Mock Scheduler from modules.scheduler
# We'll use the actual Scheduler if possible, but let's just mock the DB call for speed if needed
# Actually, let's use the real Scheduler to see if it fails.

import sys
sys.path.append(os.getcwd())

from modules.scheduler import Scheduler
from config.settings import DASHBOARD_USERNAME, DASHBOARD_PASSWORD

def verify_password(password: str, stored_hash: str) -> bool:
    try:
        salt, h = stored_hash.split('$')
        hash_obj = hashlib.pbkdf2_hmac('sha256', password.encode(), salt.encode(), 100000)
        return hash_obj.hex() == h
    except Exception as e:
        print(f"Verify failed: {e}")
        return False

def test_login(username, password):
    print(f"DEBUG: Entering login function for {username}")
    try:
        scheduler = Scheduler()
        print("DEBUG: Scheduler initialized")
        user = scheduler.get_user_by_username(username)
        print(f"DEBUG: User search result: {user is not None}")
        if user:
            print(f"DEBUG: Found user in DB: {user}")
    except Exception as e:
        print(f"DEBUG ERROR during scheduler/user fetch: {e}")
        return

    print(f"DEBUG: Login attempt for {username}")
    print(f"DEBUG: Required Admin: {DASHBOARD_USERNAME} / {DASHBOARD_PASSWORD}")
    
    try:
        if not user and username == DASHBOARD_USERNAME and password == DASHBOARD_PASSWORD:
            print("DEBUG: Falling back to admin credentials from .env")
            user = {"username": DASHBOARD_USERNAME, "role": "admin", "full_name": "Initial Admin"}
        elif user and verify_password(password, user["password_hash"]):
            print("DEBUG: Password verified against database")
            pass
        else:
            print("DEBUG: Login failed - invalid credentials")
            return
    except Exception as e:
        print(f"DEBUG ERROR during password verification: {e}")
        return

    print(f"DEBUG: Creating session for {user['username']}")
    session_id = secrets.token_hex(32)
    print(f"DEBUG: Session id: {session_id}")
    print(f"DEBUG: Success for {user['username']} ({user['role']})")

if __name__ == "__main__":
    test_login("admin", "admin@2026")
