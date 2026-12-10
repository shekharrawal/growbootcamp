from flask import Flask

import config
from dashboard.routes import bp


def create_app():
    config.ensure_dirs()
    app = Flask(__name__)
    app.register_blueprint(bp)
    return app


app = create_app()

if __name__ == "__main__":
    app.run(port=config.PORT, debug=True)