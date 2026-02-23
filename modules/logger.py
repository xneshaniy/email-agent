import os
from datetime import datetime

class Logger:
    def __init__(self, log_dir="logs"):
        self.log_dir = log_dir
        if not os.path.exists(log_dir):
            os.makedirs(log_dir)
        self.current_log_file = os.path.join(
            self.log_dir, f"outreach_{datetime.now().strftime('%Y-%m-%d')}.log"
        )

    def log(self, message, level="INFO"):
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        log_entry = f"[{timestamp}] [{level}] {message}\n"
        with open(self.current_log_file, "a", encoding="utf-8") as f:
            f.write(log_entry)

    def get_logs(self, lines=100):
        if not os.path.exists(self.current_log_file):
            return []
        with open(self.current_log_file, "r", encoding="utf-8") as f:
            return f.readlines()[-lines:]
