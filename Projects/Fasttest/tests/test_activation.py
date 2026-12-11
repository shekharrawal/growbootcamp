import pytest
from playwright.sync_api import Page, expect


@pytest.mark.smoke
def test_activation_page_opens(page: Page):
    page.goto("/")
    expect(page).to_have_title("Example Domain")


def test_activation_shows_content(page: Page):
    page.goto("/")
    expect(page.locator("p").first).to_be_visible()