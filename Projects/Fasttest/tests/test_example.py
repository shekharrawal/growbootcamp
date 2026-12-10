from playwright.sync_api import Page, expect


def test_homepage_loads(page: Page):
    page.goto("/")
    expect(page).to_have_title("Example Domain")


def test_homepage_has_heading(page: Page):
    page.goto("/")
    expect(page.locator("h1")).to_be_visible()