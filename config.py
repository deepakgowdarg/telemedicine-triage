import os
from dotenv import load_dotenv

load_dotenv()

DB_CONFIG = {
    "host": os.getenv("DB_HOST", "localhost"),
    "user": os.getenv("DB_USER", "root"),
    "password": os.getenv("DB_PASSWORD", ""),
    "database": os.getenv("DB_NAME", "telemedicine_db"),
}

SECRET_KEY = os.getenv("SECRET_KEY", "dev-only-change-me")
ADMIN_KEY = os.getenv("ADMIN_KEY", "")