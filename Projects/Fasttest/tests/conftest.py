import os
from pathlib import Path
import time
import pymysql
import pytest
from dotenv import load_dotenv

load_dotenv()

AUTH_FILE = Path(__file__).resolve().parent.parent / "auth" / "admin.json"


def _url(name: str, default: str) -> str:
    """Always return the URL with exactly one trailing slash."""
    return os.getenv(name, default).rstrip("/") + "/"


@pytest.fixture(scope="session")
def student_portal_url():
    return _url("BASE_URL", "https://qa-grow-student-portal.grow.com.np")


@pytest.fixture(scope="session")
def grow_url():
    return _url("GROW_URL", "https://qa-grow.cloudtechservice.com")


def _session_is_valid(browser, grow_url: str) -> bool:
    if not AUTH_FILE.exists():
        return False
    ctx = browser.new_context(storage_state=str(AUTH_FILE))
    page = ctx.new_page()
    page.goto(grow_url + "admin")
    valid = "/login" not in page.url
    ctx.close()
    return valid


def _login_and_save(browser, grow_url: str) -> None:
    ctx = browser.new_context()
    page = ctx.new_page()
    page.goto(grow_url + "admin/login")
    page.get_by_role("textbox", name="Email address*").fill(os.environ["ADMIN_EMAIL"])
    page.get_by_role("textbox", name="Password*").fill(os.environ["ADMIN_PASSWORD"])
    page.get_by_role("button", name="Sign in").click()
    page.wait_for_url(lambda url: "/login" not in url)
    AUTH_FILE.parent.mkdir(exist_ok=True)
    ctx.storage_state(path=str(AUTH_FILE))
    ctx.close()


@pytest.fixture(scope="session")
def admin_state(browser, grow_url):
    """Path to a valid admin session file; logs in only when needed."""
    if not _session_is_valid(browser, grow_url):
        _login_and_save(browser, grow_url)
    return str(AUTH_FILE)


@pytest.fixture
def admin_page(browser, browser_context_args, admin_state):
    """A page that is already logged in as admin."""
    ctx = browser.new_context(**{**browser_context_args, "storage_state": admin_state})
    page = ctx.new_page()
    yield page
    ctx.close()

@pytest.fixture(scope="session")
def activation_email():
    base = os.getenv("ACTIVATION_EMAIL")

    if not base:
        pytest.fail("ACTIVATION_EMAIL is missing in .env")

    if os.getenv("ACTIVATION_UNIQUE", "true").lower() != "true":
        return base  

    name, domain = base.split("@")
    return f"{name}+{int(time.time())}@{domain}"

@pytest.fixture(scope="session")
def activation_password():
    password = os.getenv("ACTIVATION_PASSWORD")

    if not password:
        pytest.fail("ACTIVATION_PASSWORD is missing in .env")

    return password

@pytest.fixture
def db():
    conn = pymysql.connect(
        host=os.environ["DB_HOST"],
        port=int(os.getenv("DB_PORT", "3306")),
        user=os.environ["DB_USER"],
        password=os.environ["DB_PASSWORD"],
        database=os.environ["DB_NAME"],
        cursorclass=pymysql.cursors.DictCursor,
        autocommit=True,
    )
    with conn.cursor() as cursor:
        yield cursor
    conn.close()