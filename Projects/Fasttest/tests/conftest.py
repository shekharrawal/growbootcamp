"""Placeholder fixtures. The suite's own conftest.py replaces this when it moves into tests/."""
import os

import pytest


@pytest.fixture(scope="session")
def base_url():
    return os.getenv("BASE_URL", "https://shekharrawal.com.np/")