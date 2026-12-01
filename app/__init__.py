from pathlib import Path
from flask import Flask, jsonify
from flask_sqlalchemy import SQLAlchemy
from config import Config

db = SQLAlchemy()


def create_app(overrides=None):
    app = Flask(__name__, instance_relative_config=True)
    app.config.from_object(Config)
    if overrides:
        app.config.update(overrides)

    Path(app.instance_path).mkdir(parents=True, exist_ok=True)
    db.init_app(app)

    from app.auth import bp as auth_bp
    from app.routes import bp
    app.register_blueprint(auth_bp)
    app.register_blueprint(bp)

    @app.errorhandler(413)
    def too_large(error):
        return jsonify({"error": "That file is too large to upload"}), 413

    @app.errorhandler(500)
    def internal_error(error):
        # Keep API clients happy — never return an HTML error page to fetch()
        return jsonify({"error": "Internal server error. Check the terminal running the app for the full traceback."}), 500

    with app.app_context():
        from app import models  # noqa: F401
        db.create_all()

    return app
