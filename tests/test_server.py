import pytest

from agent.server import origin_allowed

ALLOWED = ("localhost", "127.0.0.1")


@pytest.mark.parametrize(("origin", "host", "ok"), [
    ("http://localhost:8000", "localhost:8000", True),
    ("http://127.0.0.1:8000", "127.0.0.1:8000", True),
    (None, "localhost:8000", True),
    ("http://evil.example", "localhost:8000", False),
    ("http://evil.example:8000", "evil.example:8000", False),  # DNS rebinding
    ("http://localhost:3000", "localhost:8000", False),
    ("https://may.vi-du.ts.net", "may.vi-du.ts.net", False),
    ("null", "localhost:8000", False),
])
def test_origin(origin, host, ok):
    assert origin_allowed(origin, host, ALLOWED) is ok
