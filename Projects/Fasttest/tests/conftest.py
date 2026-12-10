"""Shared fixtures. Playwright's `page` fixture comes from pytest-playwright."""
import pytest

import config


@pytest.fixture(scope="session")
def base_url():
    return config.BASE_URL


@pytest.fixture(scope="session")
def browser_type_launch_args(browser_type_launch_args):
    return {**browser_type_launch_args, "headless": config.HEADLESS}