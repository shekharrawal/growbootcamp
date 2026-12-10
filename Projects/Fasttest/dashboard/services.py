"""Evidence, reports and history helpers."""
import json
import shutil
import subprocess
import re
import config

KINDS = {
    "screenshots": {".png", ".jpg", ".jpeg"},
    "videos": {".webm"},
    "traces": {".zip"},
}


# ---------- evidence ----------

def raw_dir(run_id):
    """Temporary folder pytest-playwright writes into during a run."""
    return config.STORAGE / "tmp" / run_id


def collect_evidence(run_id):
    """Move files from the temp folder into screenshots/, videos/ and traces/ for this run."""
    raw = raw_dir(run_id)
    if raw.is_dir():
        for file in raw.rglob("*"):
            if not file.is_file():
                continue
            for kind, extensions in KINDS.items():
                if file.suffix.lower() in extensions:
                    dest = config.FOLDERS[kind] / run_id
                    dest.mkdir(parents=True, exist_ok=True)
                    name = file.name if file.parent == raw else f"{file.parent.name}__{file.name}"
                    shutil.move(str(file), dest / name)
                    break
    shutil.rmtree(raw, ignore_errors=True)


def list_evidence():
    """{run_id: {'screenshots': [...], 'videos': [...], 'traces': [...]}}, newest first."""
    runs = {}
    for kind in KINDS:
        folder = config.FOLDERS[kind]
        if not folder.is_dir():
            continue
        for run_dir in folder.iterdir():
            if run_dir.is_dir():
                entry = runs.setdefault(run_dir.name, {k: [] for k in KINDS})
                entry[kind] = sorted(f.name for f in run_dir.iterdir() if f.is_file())
    return dict(sorted(runs.items(), reverse=True))


# ---------- reports ----------

def allure_available():
    return shutil.which("allure") is not None


def build_report(run_id):
    """Generate storage/reports/<run_id>/ from the run's Allure results. Returns True on success."""
    results = config.FOLDERS["allure-results"] / run_id
    out = config.FOLDERS["reports"] / run_id
    if not results.is_dir() or not allure_available():
        return False
    try:
        done = subprocess.run(
            ["allure", "generate", str(results), "-o", str(out)],
            capture_output=True, text=True, timeout=120,
        )
    except subprocess.TimeoutExpired:
        return False
    return done.returncode == 0 and (out / "index.html").exists()


def count_results(run_id):
    """Count passed/failed/skipped tests from the run's Allure result files."""
    counts = {"passed": 0, "failed": 0, "skipped": 0}
    folder = config.FOLDERS["allure-results"] / run_id
    for file in folder.glob("*-result.json"):
        try:
            status = json.loads(file.read_text()).get("status")
        except ValueError:
            continue
        if status == "passed":
            counts["passed"] += 1
        elif status in ("failed", "broken"):
            counts["failed"] += 1
        else:
            counts["skipped"] += 1
    return counts


# ---------- history ----------

def save_history(record):
    path = config.FOLDERS["history"] / f"{record['run_id']}.json"
    path.write_text(json.dumps(record, indent=2))


def list_history():
    """All run records, newest first."""
    records = []
    for file in config.FOLDERS["history"].glob("*.json"):
        try:
            records.append(json.loads(file.read_text()))
        except ValueError:
            continue
    return sorted(records, key=lambda r: r["run_id"], reverse=True)
# ---------- delete, cleanup, stats ----------

def delete_run(run_id):
    """Remove every file a run produced."""
    if not re.fullmatch(r"[\w-]+", run_id):
        raise ValueError("Bad run id")
    for name in ("allure-results", "reports", "screenshots", "videos", "traces"):
        shutil.rmtree(config.FOLDERS[name] / run_id, ignore_errors=True)
    shutil.rmtree(config.STORAGE / "tmp" / run_id, ignore_errors=True)
    (config.FOLDERS["logs"] / f"{run_id}.log").unlink(missing_ok=True)
    (config.FOLDERS["history"] / f"{run_id}.json").unlink(missing_ok=True)


def cleanup_old_runs(keep):
    """Keep the newest `keep` runs and delete the rest. keep <= 0 disables cleanup."""
    if keep <= 0:
        return
    for record in list_history()[keep:]:
        delete_run(record["run_id"])


def dashboard_stats():
    runs = list_history()
    recent = runs[:10]
    passed = sum(r.get("passed", 0) for r in recent)
    failed = sum(r.get("failed", 0) for r in recent)
    trend = []
    for r in reversed(recent):  # oldest to newest, left to right
        total = r.get("passed", 0) + r.get("failed", 0)
        pct = round(100 * r.get("passed", 0) / total) if total else 0
        trend.append({"run_id": r["run_id"], "status": r["status"], "pct": pct})
    return {
        "latest": runs[0] if runs else None,
        "total_runs": len(runs),
        "pass_rate": round(100 * passed / (passed + failed)) if passed + failed else None,
        "trend": trend,
    }