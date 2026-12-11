from playwright.sync_api import Page


def test_slow(page: Page):
    page.goto("/")
    page.wait_for_timeout(30000)