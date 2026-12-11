"""Everything stored per run on disk: evidence, test results, Allure report, cleanup."""
import json
import re
import shutil
import subprocess

import settings
from fasttest import store

KINDS = {
    "screenshots": {".png", ".jpg", ".jpeg"},
    "videos": {".webm"},
    "traces": {".zip"},
}
_RUN_ID = re.compile(r"[\w-]+")


def run_dir(run_id):
    """Folder for one run. Every file path goes through here, so ids are always checked."""
    if not _RUN_ID.fullmatch(run_id):
        raise ValueError("Bad run id")
    return settings.RUNS_DIR / run_id


def collect_evidence(run_id):
    """Move pytest-playwright's temp files into screenshots/, videos/ and traces/.
    Returns {original relative path: {'kind': ..., 'name': saved file name}}."""
    base = run_dir(run_id)
    raw = base / "tmp"
    moved = {}
    if raw.is_dir():
        for file in list(raw.rglob("*")):
            if not file.is_file():
                continue
            for kind, extensions in KINDS.items():
                if file.suffix.lower() in extensions:
                    dest = base / kind
                    dest.mkdir(exist_ok=True)
                    name = file.name if file.parent == raw else f"{file.parent.name}__{file.name}"
                    shutil.move(str(file), dest / name)
                    moved[file.relative_to(raw).as_posix()] = {"kind": kind, "name": name}
                    break
    shutil.rmtree(raw, ignore_errors=True)
    return moved


def read_tests(run_id, moved):
    """Per-test results written by the Fasttest pytest plugin, with their evidence attached."""
    path = run_dir(run_id) / "results.jsonl"
    tests = []
    if path.is_file():
        for line in path.read_text(encoding="utf-8").splitlines():
            try:
                rec = json.loads(line)
            except ValueError:
                continue
            tests.append({
                "name": rec["name"], "status": rec["status"],
                "duration": rec["duration"], "message": rec["message"],
                "evidence": [moved[f] for f in rec.get("files", []) if f in moved],
            })
    return tests


def summarize(tests):
    """Counts for the run record. A setup or teardown error counts as failed."""
    return {
        "passed": sum(t["status"] == "passed" for t in tests),
        "failed": sum(t["status"] in ("failed", "error") for t in tests),
        "skipped": sum(t["status"] == "skipped" for t in tests),
    }


def list_evidence():
    """{run_id: {'screenshots': [...], 'videos': [...], 'traces': [...]}}, newest first."""
    runs = {}
    if not settings.RUNS_DIR.is_dir():
        return runs
    for base in sorted(settings.RUNS_DIR.iterdir(), reverse=True):
        entry = {}
        for kind in KINDS:
            folder = base / kind
            entry[kind] = sorted(f.name for f in folder.iterdir() if f.is_file()) if folder.is_dir() else []
        if any(entry.values()):
            runs[base.name] = entry
    return runs


def allure_available():
    return shutil.which("allure") is not None


def build_report(run_id):
    """Generate <run>/report/ from <run>/allure-results/. Returns True on success."""
    base = run_dir(run_id)
    source, out = base / "allure-results", base / "report"
    if not source.is_dir() or not allure_available():
        return False
    try:
        done = subprocess.run(
            ["allure", "generate", str(source), "-o", str(out)],
            capture_output=True, text=True, timeout=120,
        )
    except subprocess.TimeoutExpired:
        return False
    return done.returncode == 0 and (out / "index.html").exists()


def delete_run(run_id):
    shutil.rmtree(run_dir(run_id), ignore_errors=True)
    store.delete_run(run_id)


def cleanup_old_runs(keep):
    """Keep the newest `keep` runs and delete the rest. keep <= 0 disables cleanup."""
    if keep <= 0:
        return
    for record in store.list_runs()[keep:]:
        if record["status"] != "running":
            delete_run(record["run_id"])