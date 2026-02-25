import os
import sqlite3
from pathlib import Path
from dotenv import load_dotenv

# Load .env
load_dotenv()

db_type = os.getenv("DB_TYPE", "sqlite").lower()

if db_type == "sqlite":
    db_path = Path("data/outreach.db")
    if db_path.exists():
        conn = sqlite3.connect(db_path)
        conn.row_factory = sqlite3.Row
        users = conn.execute("SELECT * FROM users").fetchall()
        print(f"Users found in SQLite ({db_path}):")
        for u in users:
            print(dict(u))
        conn.close()
    else:
        print(f"SQLite DB not found at {db_path}")
else:
    # Try MySQL if configured
    import pymysql
    try:
        conn = pymysql.connect(
            host=os.getenv("DB_HOST"),
            user=os.getenv("DB_USER"),
            password=os.getenv("DB_PASS"),
            database=os.getenv("DB_NAME"),
            cursorclass=pymysql.cursors.DictCursor
        )
        with conn.cursor() as cursor:
            cursor.execute("SELECT * FROM users")
            users = cursor.fetchall()
            print(f"Users found in MySQL:")
            for u in users:
                print(u)
        conn.close()
    except Exception as e:
        print(f"Error connecting to MySQL: {e}")
