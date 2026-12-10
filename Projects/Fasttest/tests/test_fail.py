from playwright.sync_api import Page, expect


def test_fails_on_purpose(page: Page):
    page.goto("/")
    expect(page).to_have_title("This title does not exist", timeout=2000)