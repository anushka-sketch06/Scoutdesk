import os
from pathlib import Path

from dotenv import load_dotenv

# Load local development settings from .env when that file exists.
load_dotenv()


class Config:
    """Application settings read from environment variables."""

    SECRET_KEY = os.getenv("FLASK_SECRET_KEY", "development-only-change-me")
    DATABASE_PATH = os.getenv(
        "DATABASE_PATH",
        str(Path(__file__).parent / "instance" / "scoutdesk.sqlite3"),
    )
