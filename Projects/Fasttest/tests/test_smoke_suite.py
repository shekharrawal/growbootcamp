import base64
import os
import re
import time

import pytest
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from playwright.sync_api import Page, expect

QUERY = 'from:info@grow.com.np subject:"Activate your GROW student portal account" newer_than:1d to:{to}'
LINK = re.compile(r"https?://[^\s<>\"]+/activate\?token=[\w-]+")


# ---------- helpers (not tests, they run when a test calls them) ----------
def _walk(part):
    yield part
    for sub in part.get("parts", []):
        yield from _walk(sub)


def latest_activation_link(to, timeout=90):
    creds = Credentials(
        None,
        refresh_token=os.environ["GMAIL_REFRESH_TOKEN"],
        token_uri="https://oauth2.googleapis.com/token",
        client_id=os.environ["GMAIL_CLIENT_ID"],
        client_secret=os.environ["GMAIL_CLIENT_SECRET"],
        scopes=["https://www.googleapis.com/auth/gmail.readonly"],
    )
    creds.refresh(Request())
    msgs = build("gmail", "v1", credentials=creds, cache_discovery=False).users().messages()  # type: ignore

    end = time.time() + timeout
    while time.time() < end:
        found = msgs.list(
            userId="me", q=QUERY.format(to=to), maxResults=1, fields="messages/id"
        ).execute().get("messages")
        if found:
            payload = msgs.get(userId="me", id=found[0]["id"], format="full").execute()["payload"]
            text = "".join(
                base64.urlsafe_b64decode(p["body"]["data"]).decode(errors="replace")
                for p in _walk(payload)
                if p.get("body", {}).get("data")
            )
            if match := LINK.search(text):
                return match.group(0)
        time.sleep(5)
    pytest.fail(f"No activation mail with an /activate link found for {to}")


# ---------- tests (run top to bottom) ----------
def test_new_student_enrollment(page: Page, grow_url, activation_email):
    page.goto(grow_url + "courses/full-stack-web-development-with-laravel-vuejs")
    response = page.request.post(
        grow_url + "api/v1/student/enroll",
        data={
            "course_id": 1,
            "batch_id": 6,
            "location": "kathmandu",
            "name": "test",
            "phone": "9800000000",
            "email": activation_email,
            "address": "test",
        },
        headers={"Accept": "application/json"},
    )

    expect(response).to_be_ok()
    assert response.status == 201


def test_admin_enrollment_conform(admin_page: Page, grow_url, activation_email):
    admin_page.goto(grow_url + "admin")
    admin_page.get_by_role("link", name="Enrollments").click()
    admin_page.locator("#input-2").fill(activation_email)

    row = admin_page.locator("tr", has_text=activation_email)
    expect(row).to_have_count(1)  # waits for the search to filter
    admin_page.wait_for_timeout(2000)
    row.get_by_role("button", name="Actions").click()  # the 3 dots

    admin_page.get_by_role("button", name="Confirm").click()
    admin_page.get_by_role("dialog").get_by_role("button", name="Confirm").click()
    expect(admin_page.get_by_role("dialog")).to_be_hidden()


def test_activation_link(page: Page, activation_email, activation_password):
    link = latest_activation_link(activation_email)
    assert "/activate?token=" in link

    page.goto(link)

    password = page.locator('input[name="password"]')
    confirm = page.locator('input[name="confirm"]')
    expect(password).to_be_visible()  # token accepted, form is shown

    password.fill(activation_password)
    confirm.fill(activation_password)
    page.get_by_role("button", name="Save password and continue").click()

    # lands on login, not logged in automatically and not on the dashboard
    expect(page).to_have_url(re.compile(r"/login"))
    expect(page).not_to_have_url(re.compile(r"/dashboard"))