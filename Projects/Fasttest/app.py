from urllib.parse import urlparse

import pymysql
from flask import Flask, abort, request

import settings
from fasttest import store
from fasttest.routes import bp


def create_app():
    settings.ensure_dirs()
    try:
        store.init()
    except pymysql.MySQLError as exc:
        raise SystemExit(
            f"Cannot use MySQL at {settings.DB_HOST}:{settings.DB_PORT} "
            f"(user '{settings.DB_USER}', database '{settings.DB_NAME}'): {exc}\n"
            "Check that MySQL is running (brew services start mysql) and the DB_* values in .env."
        )
    app = Flask(__name__)
    app.register_blueprint(bp)

    @app.before_request
    def guard():
        if request.host.split(":")[0] not in ("localhost", "127.0.0.1"):
            abort(403)  # DNS rebinding
        if request.method in ("POST", "PUT", "PATCH", "DELETE"):
            origin = request.headers.get("Origin")
            if origin and urlparse(origin).netloc != request.host:
                abort(403)  # request from another website

    return app


app = create_app()

if __name__ == "__main__":
    app.run(host=settings.HOST, port=settings.PORT, debug=settings.DEBUG)