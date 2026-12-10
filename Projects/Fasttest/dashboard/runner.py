"""Finds test files and runs pytest in the background. One run at a time."""
import ast
import os
import signal
import subprocess
import sys
import threading
from datetime import datetime

import config
from dashboard import services

_lock = threading.Lock()
_stop = threading.Event()
_proc = None
_state = {
    "run_id": None, "status": "idle", "targets": [],
    "returncode": None, "report": False, "output": [],
}


def discover_tests():
    """Return [{'file': 'test_x.py', 'tests': ['test_a', 'Class::test_b']}] for tests/."""
    found = []
    for path in sorted(config.TESTS_DIR.glob("test_*.py")):
        names = []
        try:
            tree = ast.parse(path.read_text())
            for node in tree.body:
                if isinstance(node, ast.FunctionDef) and node.name.startswith("test_"):
                    names.append(node.name)
                elif isinstance(node, ast.ClassDef) and node.name.startswith("Test"):
                    names += [
                        f"{node.name}::{m.name}"
                        for m in node.body
                        if isinstance(m, ast.FunctionDef) and m.name.startswith("test_")
                    ]
        except SyntaxError:
            pass
        found.append({"file": path.name, "tests": names})
    return found


def _valid_targets():
    valid = set()
    for item in discover_tests():
        valid.add(item["file"])
        valid.update(f"{item['file']}::{name}" for name in item["tests"])
    return valid


def start(targets):
    """Start a run. Raises ValueError for bad targets, RuntimeError if busy."""
    global _proc
    if not targets or not set(targets) <= _valid_targets():
        raise ValueError("Unknown or empty test selection")
    with _lock:
        if _state["status"] == "running":
            raise RuntimeError("A run is already in progress")
        run_id = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
        _stop.clear()
        _proc = None
        _state.update(
            run_id=run_id, status="running", targets=targets,
            returncode=None, report=False, output=[],
        )
    threading.Thread(target=_execute, args=(run_id, targets), daemon=True).start()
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


def _execute(run_id, targets):
    global _proc
    started = datetime.now()
    log_path = config.FOLDERS["logs"] / f"{run_id}.log"
    shot = "on" if config.EVIDENCE == "all" else "only-on-failure"
    keep = "on" if config.EVIDENCE == "all" else "retain-on-failure"
    cmd = [
        sys.executable, "-m", "pytest", *[f"tests/{t}" for t in targets], "-v", "--color=no",
        "--screenshot", shot, "--video", keep, "--tracing", keep,
        "--output", str(services.raw_dir(run_id)),
        "--alluredir", str(config.FOLDERS["allure-results"] / run_id),
    ]
    env = {**os.environ, "PYTHONUNBUFFERED": "1"}
    code = -1
    try:
        proc = subprocess.Popen(
            cmd, cwd=config.BASE_DIR, env=env, stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT, text=True, bufsize=1,
            start_new_session=True,  # own process group so Stop can kill the browser too
        )
        _proc = proc
        assert proc.stdout is not None  # we asked for PIPE, so it exists
        with log_path.open("w") as log:
            for line in proc.stdout:
                log.write(line)
                log.flush()
                _state["output"].append(line)
            code = proc.wait()
            if _stop.is_set():
                note = "\n--- Run stopped by user ---\n"
                log.write(note)
                _state["output"].append(note)
    except Exception as exc:  # keep the dashboard alive whatever happens
        _state["output"].append(f"Runner error: {exc}\n")

    services.collect_evidence(run_id)

    _state["output"].append("\nGenerating Allure report...\n")
    report = services.build_report(run_id)
    if report:
        _state["output"].append("Report ready.\n")
    elif not services.allure_available():
        _state["output"].append("Report skipped: Allure CLI not found (brew install allure).\n")
    else:
        _state["output"].append("Report skipped: Allure could not build a report.\n")

    if _stop.is_set():
        status = "stopped"
    else:
        status = "passed" if code == 0 else "failed"

    services.save_history({
        "run_id": run_id,
        "targets": targets,
        "status": status,
        "returncode": code,
        "started": started.isoformat(timespec="seconds"),
        "duration": round((datetime.now() - started).total_seconds(), 1),
        **services.count_results(run_id),
        "report": report,
    })
    services.cleanup_old_runs(config.KEEP_RUNS)
    _state.update(returncode=code, report=report, status=status)


def get_state():
    return {**_state, "output": "".join(_state["output"])}