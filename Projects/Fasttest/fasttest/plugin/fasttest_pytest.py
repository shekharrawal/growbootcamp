"""Pytest plugin loaded by Fasttest (-p fasttest_pytest). Writes one JSON line per test:
outcome, duration, error message, and the evidence files that test created."""
import json
import os

import pytest

_OUT = os.environ.get("FASTTEST_RESULTS")  # file to append results to
_RAW = os.environ.get("FASTTEST_RAW")      # pytest-playwright's --output folder
_RANK = {"passed": 0, "skipped": 1, "failed": 2, "error": 3}  # worst outcome wins
_current = {}


def _snapshot():
    found = {}
    if _RAW and os.path.isdir(_RAW):
        for root, _dirs, files in os.walk(_RAW):
            for name in files:
                path = os.path.join(root, name)
                try:
                    found[path] = os.stat(path).st_mtime_ns
                except OSError:
                    pass
    return found


def _message(report):
    longrepr = report.longrepr
    crash = getattr(longrepr, "reprcrash", None)
    if crash is not None:
        text = crash.message
    elif isinstance(longrepr, tuple):  # skips: (path, line, reason)
        text = str(longrepr[2])
    else:
        text = str(longrepr or "")
    return text.strip()[:2000]


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_protocol(item, nextitem):
    before = _snapshot()
    _current[item.nodeid] = {"name": item.nodeid, "status": "passed", "duration": 0.0, "message": ""}
    yield
    record = _current.pop(item.nodeid)
    root = os.path.abspath(_RAW) if _RAW else ""
    record["files"] = sorted(
        os.path.relpath(path, root).replace(os.sep, "/")
        for path, stamp in _snapshot().items()
        if before.get(path) != stamp
    )
    if _OUT:
        with open(_OUT, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(record) + "\n")


def pytest_runtest_logreport(report):
    record = _current.get(report.nodeid)
    if record is None:
        return
    record["duration"] += report.duration
    if report.failed:
        status = "failed" if report.when == "call" else "error"
    elif report.skipped:
        status = "skipped"
    else:
        return
    if _RANK[status] > _RANK[record["status"]]:
        record["status"] = status
        record["message"] = _message(report)