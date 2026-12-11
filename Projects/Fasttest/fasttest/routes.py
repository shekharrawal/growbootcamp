from flask import Blueprint, abort, jsonify, render_template, request, send_from_directory

import settings
from fasttest import results, store
from fasttest import runner as test_runner

bp = Blueprint("dashboard", __name__)


def _run_dir_or_404(run_id):
    try:
        return results.run_dir(run_id)
    except ValueError:
        abort(404)


@bp.route("/")
def dashboard():
    folders = {"runs": settings.RUNS_DIR.is_dir()}
    all_targets = [t["file"] for t in test_runner.discover_tests()["tree"]]
    return render_template(
        "dashboard.html", folders=folders, base_url=settings.BASE_URL,
        stats=store.stats(), all_targets=all_targets,
    )


@bp.route("/runner")
def runner():
    found = test_runner.discover_tests()
    return render_template(
        "runner.html", tree=found["tree"], error=found["error"],
        headed=not settings.HEADLESS, base_url=settings.BASE_URL,
    )


@bp.route("/reports")
def reports():
    runs = [r for r in store.list_runs() if r["report"]]
    return render_template("reports.html", runs=runs, allure_ok=results.allure_available())


@bp.route("/evidence")
def evidence():
    return render_template("evidence.html", runs=results.list_evidence())


@bp.route("/history")
def history():
    return render_template("history.html", runs=store.list_runs())

@bp.route("/runs/<run_id>")
def run_detail(run_id):
    _run_dir_or_404(run_id)
    run = store.get_run(run_id)
    if run is None:
        abort(404)
    rank = {"failed": 0, "error": 0, "skipped": 1, "passed": 2}  # failures first
    tests = sorted(store.list_tests(run_id), key=lambda t: rank.get(t["status"], 3))
    return render_template("run.html", run=run, tests=tests)

@bp.get("/files/<kind>/<run_id>/<name>")
def serve_file(kind, run_id, name):
    if kind not in results.KINDS:
        abort(404)
    return send_from_directory(_run_dir_or_404(run_id) / kind, name)


@bp.get("/report/<run_id>/", defaults={"name": "index.html"})
@bp.get("/report/<run_id>/<path:name>")
def serve_report(run_id, name):
    return send_from_directory(_run_dir_or_404(run_id) / "report", name)


@bp.get("/log/<run_id>")
def serve_log(run_id):
    return send_from_directory(_run_dir_or_404(run_id), "run.log", mimetype="text/plain")


@bp.post("/api/run")
def api_run():
    body = request.get_json(silent=True) or {}
    try:
        run_id = test_runner.start(body.get("targets", []), body.get("options"))
    except ValueError as exc:
        return jsonify(error=str(exc)), 400
    except RuntimeError as exc:
        return jsonify(error=str(exc)), 409
    return jsonify(run_id=run_id)


@bp.post("/api/stop")
def api_stop():
    try:
        test_runner.stop()
    except RuntimeError as exc:
        return jsonify(error=str(exc)), 409
    return jsonify(ok=True)


@bp.post("/api/discover")
def api_discover():
    test_runner.discover_tests(force=True)
    return jsonify(ok=True)


@bp.get("/api/status")
def api_status():
    since = request.args.get("since", 0, type=int)
    return jsonify(test_runner.get_state(since, request.args.get("run") or None))


@bp.delete("/api/runs/<run_id>")
def api_delete_run(run_id):
    _run_dir_or_404(run_id)
    state = test_runner.get_state()
    if state["run_id"] == run_id and state["status"] == "running":
        return jsonify(error="That run is still in progress"), 409
    results.delete_run(run_id)
    return jsonify(ok=True)