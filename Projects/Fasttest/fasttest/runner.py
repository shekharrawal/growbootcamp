"""Finds tests, runs pytest in the background, tracks live progress. One run at a time."""
import atexit
import os
import re
import signal
import subprocess
import sys
import threading
from datetime import datetime
from pathlib import Path

import settings
from fasttest import results, store

_lock = threading.Lock()
_collect_lock = threading.Lock()
_stop = threading.Event()
_proc = None
_state = {
    "run_id": None, "status": "idle", "targets": [], "options": {},
    "returncode": None, "report": False, "total": None, "tests": [], "output": [],
    "pending": None,
}
_cache = {"sig": None, "tree": [], "error": None}

BROWSERS = ("chromium", "firefox", "webkit")
PLUGIN_DIR = Path(__file__).resolve().parent / "plugin"
SKIP_DIRS = {"venv", "node_modules", "__pycache__", "site-packages"}

_NODE = re.compile(r"^[\w./-]+\.py::")
_RESULT = re.compile(r"^(\S+\.py::.+?)\s+(PASSED|FAILED|SKIPPED|ERROR|XFAIL|XPASS)\b")
_COUNT = re.compile(r"collected (\d+) items?")
_SELECTED = re.compile(r"(\d+) selected")
_BARE_RESULT = re.compile(r"^(PASSED|FAILED|SKIPPED|ERROR|XFAIL|XPASS)\b")
_NODE_START = re.compile(r"^(\S+\.py::\S+)")


def _env(base_url="", headed=None):
    """Environment for pytest. Your tests can read BASE_URL and HEADLESS from it."""
    if headed is None:
        headed = not settings.HEADLESS
    env = {**os.environ, "PYTHONUNBUFFERED": "1", "HEADLESS": "false" if headed else "true"}
    base_url = base_url or settings.BASE_URL
    if base_url:
        env["BASE_URL"] = base_url
    return env


# ---------- finding tests ----------

def _suite_signature():
    """Changes whenever a .py file in tests/ is added, removed or edited."""
    stamps = [
        p.stat().st_mtime
        for p in settings.SUITE_DIR.rglob("*.py")
        if not any(part in SKIP_DIRS or part.startswith(".") for part in p.relative_to(settings.SUITE_DIR).parts)
    ]
    return len(stamps), max(stamps, default=0)


def _collect():
    """Ask pytest which tests exist. Returns (tree, error_text_or_None)."""
    try:
        done = subprocess.run(
            [sys.executable, "-m", "pytest", "--collect-only", "-q", "--color=no", "-o", "addopts="],
            cwd=settings.SUITE_DIR, env=_env(), capture_output=True, text=True, timeout=60,
        )
    except subprocess.TimeoutExpired:
        return [], "Finding tests took longer than 60 seconds."

    tree = {}
    for line in done.stdout.splitlines():
        line = line.strip()
        if _NODE.match(line):
            file, _, name = line.partition("::")
            tree.setdefault(file, []).append(name)

    error = None
    if done.returncode not in (0, 5):  # 5 = nothing collected, which is not an error
        error = "\n".join((done.stdout + done.stderr).strip().splitlines()[-20:])

    return [{"file": f, "tests": t} for f, t in sorted(tree.items())], error


def discover_tests(force=False):
    """{'tree': [{'file': ..., 'tests': [...]}], 'error': text or None}. Cached until tests/ changes."""
    with _collect_lock:
        sig = _suite_signature()
        if force or sig != _cache["sig"]:
            tree, error = _collect()
            _cache.update(sig=sig, tree=tree, error=error)
        return {"tree": _cache["tree"], "error": _cache["error"]}


def _valid_targets():
    valid = set()
    for item in discover_tests()["tree"]:
        valid.add(item["file"])
        valid.update(f"{item['file']}::{name}" for name in item["tests"])
    return valid


# ---------- options ----------

def _clean_options(raw):
    raw = raw or {}

    browser = raw.get("browser") or "chromium"
    if browser not in BROWSERS:
        raise ValueError("Unknown browser")

    base_url = str(raw.get("base_url") or "").strip()
    if base_url and not re.fullmatch(r"https?://\S+", base_url):
        raise ValueError("Base URL must start with http:// or https://")

    opts = {
        "browser": browser,
        "headed": bool(raw.get("headed", not settings.HEADLESS)),
        "base_url": base_url,
    }

    # marker and keyword must always exist in opts, because _run reads them.
    for key in ("marker", "keyword"):
        value = str(raw.get(key) or "").strip()
        if len(value) > 200:
            raise ValueError(f"The {key} filter is too long")
        opts[key] = value

    return opts


# ---------- running ----------

def start(targets, options=None):
    """Start a run. Raises ValueError for bad input, RuntimeError if busy."""
    global _proc

    opts = _clean_options(options)

    if not isinstance(targets, list) or not all(isinstance(t, str) for t in targets):
        raise ValueError("Unknown or empty test selection")

    if not targets or not set(targets) <= _valid_targets():
        raise ValueError("Unknown or empty test selection")

    with _lock:
        if _state["status"] == "running":
            raise RuntimeError("A run is already in progress")

        started = datetime.now()
        run_id = started.strftime("%Y-%m-%d_%H-%M-%S")

        store.create_run(run_id, targets, started, opts)
        results.run_dir(run_id).mkdir(parents=True, exist_ok=True)

        _stop.clear()
        _proc = None

        _state.update(
            run_id=run_id, status="running", targets=targets, options=opts,
            returncode=None, report=False, total=None, tests=[], output=[],
            pending=None,
        )

    threading.Thread(
        target=_execute,
        args=(run_id, targets, started, opts),
        daemon=True,
    ).start()

    return run_id


def stop():
    """Stop the current run, including the browser it started."""
    with _lock:
        if _state["status"] != "running" or _proc is None:
            raise RuntimeError("No run in progress")

        _stop.set()

        try:
            os.killpg(os.getpgid(_proc.pid), signal.SIGTERM)
        except ProcessLookupError:
            pass


@atexit.register
def _kill_on_exit():
    """Don't leave pytest or a browser running when the dashboard is closed."""
    if _proc is not None and _proc.poll() is None:
        try:
            os.killpg(os.getpgid(_proc.pid), signal.SIGTERM)
        except ProcessLookupError:
            pass


def _track(line):
    """Pick the live progress out of pytest's -v output (works with -s too)."""
    selected = _SELECTED.search(line)
    collected = _COUNT.search(line)

    if selected:
        _state["total"] = int(selected.group(1))
    elif collected:
        _state["total"] = int(collected.group(1))

    # Normal case: "file.py::test PASSED"
    match = _RESULT.match(line)
    if match:
        _state["tests"].append({
            "name": match.group(1),
            "status": match.group(2).lower(),
        })
        _state["pending"] = None
        return

    # With -s the status arrives alone on a later line, after the test's prints
    bare = _BARE_RESULT.match(line)
    if bare and _state.get("pending"):
        _state["tests"].append({
            "name": _state["pending"],
            "status": bare.group(1).lower(),
        })
        _state["pending"] = None
        return

    # A test name followed by print output: remember it until the status shows up
    start_match = _NODE_START.match(line)
    if start_match:
        _state["pending"] = start_match.group(1)


# ---------- executing tests ----------

def _execute(run_id, targets, started, opts):
    """Runs in a thread. Whatever goes wrong, the run ends instead of hanging on "running"."""
    try:
        _run(run_id, targets, started, opts)
    except Exception as exc:
        _state["output"].append(f"\nRun crashed: {type(exc).__name__}: {exc}\n")
        try:
            store.finish_run(
                run_id, "failed", -1,
                round((datetime.now() - started).total_seconds(), 1),
                report=False,
                **results.summarize([]),
            )
        except Exception as save_exc:
            _state["output"].append(f"Could not save the run record: {save_exc}\n")
        _state.update(returncode=-1, report=False, status="failed")


def _run(run_id, targets, started, opts):
    global _proc

    base = results.run_dir(run_id)
    shot = "on" if settings.EVIDENCE == "all" else "only-on-failure"
    keep = "on" if settings.EVIDENCE == "all" else "retain-on-failure"
    base_url = opts.get("base_url") or settings.BASE_URL
    browser = opts.get("browser") or "chromium"
    headed = bool(opts.get("headed", not settings.HEADLESS))

    cmd = [
        sys.executable, "-m", "pytest", *targets, "-v", "-s", "--color=no",
        "-p", "fasttest_pytest",
        "--browser", browser,
        "--screenshot", shot, "--video", keep, "--tracing", keep,
        "--output", str(base / "tmp"),
        "--alluredir", str(base / "allure-results"),
    ]

    if headed:
        cmd.append("--headed")

    if base_url:
        cmd += ["--base-url", base_url]

    if opts.get("marker"):
        cmd += ["-m", opts["marker"]]

    if opts.get("keyword"):
        cmd += ["-k", opts["keyword"]]

    env = _env(base_url, headed)
    env["FASTTEST_RESULTS"] = str(base / "results.jsonl")
    env["FASTTEST_RAW"] = str(base / "tmp")
    env["PYTHONPATH"] = os.pathsep.join(
        filter(None, [str(PLUGIN_DIR), env.get("PYTHONPATH")])
    )

    code = -1

    try:
        proc = subprocess.Popen(
            cmd,
            cwd=settings.SUITE_DIR,
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            bufsize=1,
            start_new_session=True,  # own process group so Stop can kill the browser too
        )

        _proc = proc

        assert proc.stdout is not None  # we asked for PIPE, so it exists

        with (base / "run.log").open("w") as log:
            for line in proc.stdout:
                log.write(line)
                log.flush()
                _track(line)
                _state["output"].append(line)

            code = proc.wait()

            if _stop.is_set():
                note = "\n--- Run stopped by user ---\n"
                log.write(note)
                _state["output"].append(note)

    except Exception as exc:  # keep the dashboard alive whatever happens
        _state["output"].append(f"Runner error: {exc}\n")

    tests = []

    try:
        moved = results.collect_evidence(run_id)
        tests = results.read_tests(run_id, moved)
        store.save_tests(run_id, tests)
    except Exception as exc:
        _state["output"].append(f"Could not save test results: {exc}\n")

    report = False

    try:
        _state["output"].append("\nGenerating Allure report...\n")
        report = results.build_report(run_id)

        if report:
            _state["output"].append("Report ready.\n")
        elif not results.allure_available():
            _state["output"].append("Report skipped: Allure CLI not found (brew install allure).\n")
        else:
            _state["output"].append("Report skipped: Allure could not build a report.\n")
    except Exception as exc:
        _state["output"].append(f"Report error: {exc}\n")

    if _stop.is_set():
        status = "stopped"
    else:
        status = "passed" if code == 0 else "failed"

    try:
        store.finish_run(
            run_id,
            status,
            code,
            round((datetime.now() - started).total_seconds(), 1),
            report=report,
            **results.summarize(tests),
        )
        results.cleanup_old_runs(settings.KEEP_RUNS)
    except Exception as exc:
        _state["output"].append(f"Could not save the run record: {exc}\n")

    # Status goes last so the page only shows "finished" once everything is saved.
    _state.update(returncode=code, report=report, status=status)


def get_state(since=0, run=None):
    """Current state. Output is sent from line `since`, or from the start if `run` isn't the current run."""
    reset = run != _state["run_id"]
    lines = _state["output"]
    end = len(lines)

    return {
        "run_id": _state["run_id"],
        "status": _state["status"],
        "targets": _state["targets"],
        "options": _state["options"],
        "returncode": _state["returncode"],
        "report": _state["report"],
        "total": _state["total"],
        "tests": list(_state["tests"]),
        "output": "".join(lines[0 if reset else max(since, 0):end]),
        "next": end,
        "reset": reset,
    }