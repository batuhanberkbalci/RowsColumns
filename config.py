"""Application configuration, read from environment variables (or a local .env file).

No credentials are hard-coded here. Copy .env.example to .env and fill in your own values.
"""
import os

from dotenv import load_dotenv

load_dotenv()


def _flag(name, default="0"):
    return os.environ.get(name, default).strip().lower() in ("1", "true", "yes", "on")


class Config:
    DATABASE_URL = os.environ.get(
        "DATABASE_URL", "postgresql://postgres:postgres@localhost:5432/equipment_db"
    )
    SECRET_KEY = os.environ.get("SECRET_KEY", "dev-only-insecure-key")
    # Temporary "log in as" page until the real login (FR-01) exists. Never enable in the final demo.
    DEV_LOGIN = _flag("DEV_LOGIN", "0")
    # All TIMESTAMP columns are stored and shown in Istanbul local time (NFR-03).
    DB_TIMEZONE = "Europe/Istanbul"
    TESTING = False


class TestConfig(Config):
    TESTING = True
    DATABASE_URL = os.environ.get(
        "TEST_DATABASE_URL", "postgresql://postgres:postgres@localhost:5432/equipment_test"
    )
    WTF_CSRF_ENABLED = False
    DEV_LOGIN = True
