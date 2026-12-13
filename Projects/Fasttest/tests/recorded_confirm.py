import pytest
import re
from playwright.sync_api import Page, expect


@pytest.fixture(scope="session")
def browser_context_args(browser_context_args, playwright):
    return {"storage_state": "auth/admin.json"}


def test_example(page: Page) -> None:
    page.goto("https://qa-grow.cloudtechservice.com/admin/login")
    page.get_by_role("textbox", name="Email address*").click()
    page.get_by_role("textbox", name="Email address*").fill("admin@gmail.com")
    page.get_by_role("textbox", name="Email address*").press("Tab")
    page.get_by_role("textbox", name="Password*").fill("admin")
    page.get_by_role("textbox", name="Password*").press("Enter")
