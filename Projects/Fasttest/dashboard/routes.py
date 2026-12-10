import re

from flask import Blueprint, abort, jsonify, render_template, request, send_from_directory

import config
from dashboard import runner as test_runner
from dashboard import services

bp = Blueprint("dashboard", __name__)

RUN_ID = re.compile(r"[\w-]+")


@bp.route("/")
def dashboard():
    folders = {name: path.is_dir() for name, path in config.FOLDERS.items()}
    all_targets = [t["file"] for t in test_runner.discover_tests()]
    return render_template(
        "dashboard.html", folders=folders, base_url=config.BASE_URL,
        stats=services.dashboard_stats(), all_targets=all_targets,
    )


@bp.route("/runner")
def runner():
    return render_template("runner.html", tests=test_runner.discover_tests())


@bp.route("/reports")
def reports():
    runs = [r for r in services.list_history() if r.get("report")]
    return render_template("reports.html", runs=runs, allure_ok=services.allure_available())


@bp.route("/evidence")
def evidence():
    return render_template("evidence.html", runs=services.list_evidence())


@bp.route("/history")
def history():
    return render_template("history.html", runs=services.list_history())


@bp.get("/files/<kind>/<run_id>/<name>")
def serve_file(kind, run_id, name):
    if kind not in services.KINDS or not RUN_ID.fullmatch(run_id):
        abort(404)
    return send_from_directory(config.FOLDERS[kind] / run_id, name)


@bp.get("/report/<run_id>/", defaults={"name": "index.html"})
@bp.get("/report/<run_id>/<path:name>")
def serve_report(run_id, name):
    if not RUN_ID.fullmatch(run_id):
        abort(404)
    return send_from_directory(config.FOLDERS["reports"] / run_id, name)


@bp.get("/log/<run_id>")
def serve_log(run_id):
    if not RUN_ID.fullmatch(run_id):
        abort(404)
    return send_from_directory(
        config.FOLDERS["logs"], f"{run_id}.log", mimetype="text/plain"
    )


@bp.post("/api/run")
def api_run():
    targets = (request.get_json(silent=True) or {}).get("targets", [])
    try:
        run_id = test_runner.start(targets)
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


@bp.get("/api/status")
def api_status():
    return jsonify(test_runner.get_state())


@bp.delete("/api/runs/<run_id>")
def api_delete_run(run_id):
    if not RUN_ID.fullmatch(run_id):
        abort(404)
    state = test_runner.get_state()
    if state["run_id"] == run_id and state["status"] == "running":
        return jsonify(error="That run is still in progress"), 409
    services.delete_run(run_id)
    return jsonify(ok=True)