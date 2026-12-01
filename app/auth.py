from functools import wraps
from flask import Blueprint, g, jsonify, request, session
from werkzeug.security import check_password_hash, generate_password_hash
from app import db
from app.models import RunningProfile, User

bp = Blueprint("auth", __name__)


def current_user():
    user_id = session.get("user_id")
    if user_id is None:
        return None
    return db.session.get(User, user_id)


def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        user = current_user()
        if user is None:
            return jsonify({"error": "Not logged in"}), 401
        g.user = user
        return view(*args, **kwargs)
    return wrapped


def start_session(user):
    session.clear()
    session["user_id"] = user.id
    session.permanent = True


@bp.post("/api/register")
def register():
    data = request.get_json(silent=True) or {}
    email = str(data.get("email", "")).strip().lower()
    password = str(data.get("password", ""))
    name = str(data.get("name", "")).strip()[:60]

    if "@" not in email or len(email) > 120:
        return jsonify({"error": "Enter a valid email address"}), 400
    if len(password) < 8:
        return jsonify({"error": "Password must be at least 8 characters"}), 400

    try:
        if User.query.filter_by(email=email).first() is not None:
            return jsonify({"error": "An account with that email already exists"}), 400

        # scrypt is the modern default but some Python builds (especially certain
        # macOS / minimal OpenSSL installs) ship without hashlib.scrypt.
        # pbkdf2:sha256 is available everywhere and still strong for this use case.
        user = User(
            email=email,
            name=name or None,
            password_hash=generate_password_hash(password, method="pbkdf2:sha256"),
        )
        db.session.add(user)
        db.session.flush()
        # Benchmarks start empty so nobody gets a plan built on someone else's numbers
        db.session.add(RunningProfile(user_id=user.id))
        db.session.commit()
    except Exception as exc:
        db.session.rollback()
        # Surface a usable message instead of a raw 500 HTML page
        return jsonify({"error": f"Could not create account: {type(exc).__name__}: {exc}"}), 500

    start_session(user)
    return jsonify({"email": user.email, "name": user.name})


@bp.post("/api/login")
def login():
    data = request.get_json(silent=True) or {}
    email = str(data.get("email", "")).strip().lower()
    password = str(data.get("password", ""))

    user = User.query.filter_by(email=email).first()
    if user is None or not check_password_hash(user.password_hash, password):
        return jsonify({"error": "Wrong email or password"}), 401

    start_session(user)
    return jsonify({"email": user.email, "name": user.name})


@bp.post("/api/logout")
def logout():
    session.clear()
    return jsonify({"ok": True})


@bp.get("/api/me")
@login_required
def me():
    return jsonify({"email": g.user.email, "name": g.user.name})
