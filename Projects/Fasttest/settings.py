"""Fasttest settings. Called settings.py because the suite in tests/ owns config.py."""
import os
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")

HOST = "127.0.0.1"  # local only
PORT = int(os.getenv("PORT", "5000"))
DEBUG = os.getenv("DEBUG", "false").lower() == "true"
BASE_URL = os.getenv("BASE_URL", "")  # empty = let the suite decide
HEADLESS = os.getenv("HEADLESS", "true").lower() != "false"
EVIDENCE = os.getenv("EVIDENCE", "failures").lower()  # "failures" or "all"
KEEP_RUNS = int(os.getenv("KEEP_RUNS", "50"))

DB_HOST = os.getenv("DB_HOST", "127.0.0.1")
DB_PORT = int(os.getenv("DB_PORT", "3306"))
DB_USER = os.getenv("DB_USER", "root")
DB_PASSWORD = os.getenv("DB_PASSWORD", "")
DB_NAME = os.getenv("DB_NAME", "fasttest")

SUITE_DIR = BASE_DIR / "tests"
STORAGE = BASE_DIR / "storage"
RUNS_DIR = STORAGE / "runs"


def ensure_dirs():
    RUNS_DIR.mkdir(parents=True, exist_ok=True)