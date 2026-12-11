import os
from dotenv import load_dotenv

load_dotenv()


def _clean(name, default=""):
    # Remove spaces and line breaks that can sneak in when copying values
    return os.getenv(name, default).strip()


DB_CONFIG = {
    "host": _clean("DB_HOST", "localhost"),
    "port": int(_clean("DB_PORT", "3306") or "3306"),
    "user": _clean("DB_USER", "root"),
    "password": os.getenv("DB_PASSWORD", ""),  # passwords are kept exactly as typed
    "database": _clean("DB_NAME", "telemedicine_db"),
}

SECRET_KEY = _clean("SECRET_KEY", "dev-only-change-me")
ADMIN_KEY = _clean("ADMIN_KEY", "")