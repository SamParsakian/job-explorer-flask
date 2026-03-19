import os

from dotenv import load_dotenv
from flask import Flask

from app.routes.main import bp as main_bp

load_dotenv()


def create_app() -> Flask:
    app = Flask(__name__, template_folder="templates", static_folder="static")
    app.config["SECRET_KEY"] = os.getenv("SECRET_KEY", "dev-change-me")

    app.register_blueprint(main_bp)

    return app
