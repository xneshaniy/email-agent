import secrets
import hashlib
import sqlite3
import os
from pathlib import Path

def hash_password(password: str) -> str:
    salt = secrets.token_hex(16)
    hash_obj = hashlib.pbkdf2_hmac('sha256', password.encode(), salt.encode(), 100000)
    return f"{salt}${hash_obj.hex()}"

def create_admin():
    username = "admin"
    password = "admin@2026"
    pwd_hash = hash_password(password)
    
    db_path = Path("data/outreach.db")
    if not db_path.exists():
        print(f"Database not found at {db_path}")
        return

    conn = sqlite3.connect(db_path)
    try:
        conn.execute(
            "INSERT OR REPLACE INTO users (username, password_hash, role, full_name) VALUES (?, ?, ?, ?)",
            (username, pwd_hash, "admin", "System Administrator")
        )
        conn.commit()
        print(f"User '{username}' created/updated successfully with password: {password}")
    except Exception as e:
        print(f"Error creating user: {e}")
    finally:
        conn.close()

if __name__ == "__main__":
    create_admin()
