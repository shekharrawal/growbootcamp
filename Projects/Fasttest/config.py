"""Central settings and storage paths. Every generated file lives in storage/."""
import os
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")

PORT = int(os.getenv("PORT", "5000"))
BASE_URL = os.getenv("BASE_URL", "https://example.com")
HEADLESS = os.getenv("HEADLESS", "true").lower() != "false"
EVIDENCE = os.getenv("EVIDENCE", "failures").lower()  # "failures" or "all"
KEEP_RUNS = int(os.getenv("KEEP_RUNS", "50"))

TESTS_DIR = BASE_DIR / "tests"
STORAGE = BASE_DIR / "storage"

FOLDERS = {
    "reports": STORAGE / "reports",
    "allure-results": STORAGE / "allure-results",
    "screenshots": STORAGE / "screenshots",
    "videos": STORAGE / "videos",
    "traces": STORAGE / "traces",
    "logs": STORAGE / "logs",
    "history": STORAGE / "history",
}


def ensure_dirs():
    for path in FOLDERS.values():
        path.mkdir(parents=True, exist_ok=True)