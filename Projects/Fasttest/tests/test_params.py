import pytest


@pytest.mark.parametrize("a,b,total", [(1, 2, 3), (2, 2, 4), (5, 5, 10)])
def test_addition(a, b, total):
    assert a + b == total