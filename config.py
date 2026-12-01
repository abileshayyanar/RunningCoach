import os
import secrets
from datetime import timedelta
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent


def load_secret_key():
    # Use the SECRET_KEY environment variable if set; otherwise make a random
    # key once and keep it in instance/ so logins survive restarts.
    key = os.environ.get("SECRET_KEY")
    if key:
        return key
    path = BASE_DIR / "instance" / "secret_key.txt"
    path.parent.mkdir(exist_ok=True)
    if not path.exists():
        path.write_text(secrets.token_hex(32))
    return path.read_text().strip()


class Config:
    SECRET_KEY = load_secret_key()
    SQLALCHEMY_DATABASE_URI = f"sqlite:///{BASE_DIR / 'instance' / 'running.db'}"
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    SESSION_COOKIE_SAMESITE = "Lax"
    PERMANENT_SESSION_LIFETIME = timedelta(days=30)
    MAX_CONTENT_LENGTH = 300 * 1024 * 1024  # Apple Health exports can be large
