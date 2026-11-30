from datetime import datetime, timedelta, timezone
from functools import wraps
import logging

import jwt
from flask import Blueprint, current_app, g, jsonify, request, session
from sqlalchemy import or_

from app.models import User, db

auth_bp = Blueprint("auth", __name__, url_prefix="/api/auth")
logger = logging.getLogger("notes_app.auth")


def generate_token(user: User) -> str:
    now = datetime.now(timezone.utc)
    payload = {
        "sub": str(user.id),
        "username": user.username,
        "iat": now,
        "exp": now + timedelta(hours=current_app.config["JWT_EXPIRATION_HOURS"]),
    }
    return jwt.encode(payload, current_app.config["JWT_SECRET_KEY"], algorithm="HS256")


def decode_token(token: str) -> dict:
    return jwt.decode(
        token,
        current_app.config["JWT_SECRET_KEY"],
        algorithms=["HS256"],
    )


def login_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        user_id = None
        auth_header = request.headers.get("Authorization", "")

        if auth_header.startswith("Bearer "):
            token = auth_header.split(" ", 1)[1].strip()
            try:
                payload = decode_token(token)
                user_id = int(payload["sub"])
            except jwt.ExpiredSignatureError:
                return jsonify({"error": "Authentication token has expired", "status": 401}), 401
            except (jwt.InvalidTokenError, KeyError, ValueError):
                return jsonify({"error": "Invalid authentication token", "status": 401}), 401
        elif session.get("user_id"):
            user_id = session.get("user_id")

        if not user_id:
            return jsonify({"error": "Authentication required", "status": 401}), 401

        user = db.session.get(User, user_id)
        if not user:
            session.clear()
            return jsonify({"error": "User account not found", "status": 401}), 401

        g.current_user = user
        return fn(*args, **kwargs)

    return wrapper


@auth_bp.route("/register", methods=["POST"])
def register():
    from app import AUTH_EVENTS_TOTAL

    data = request.get_json(silent=True) or {}
    username = (data.get("username") or "").strip()
    email = (data.get("email") or "").strip().lower()
    password = data.get("password") or ""

    if not username or len(username) < 3:
        AUTH_EVENTS_TOTAL.labels(event="register", outcome="validation_error").inc()
        return jsonify({"error": "Username must be at least 3 characters long", "status": 400}), 400
    if not email or "@" not in email:
        AUTH_EVENTS_TOTAL.labels(event="register", outcome="validation_error").inc()
        return jsonify({"error": "A valid email address is required", "status": 400}), 400
    if len(password) < 6:
        AUTH_EVENTS_TOTAL.labels(event="register", outcome="validation_error").inc()
        return jsonify({"error": "Password must be at least 6 characters long", "status": 400}), 400

    existing = User.query.filter(or_(User.username == username, User.email == email)).first()
    if existing:
        AUTH_EVENTS_TOTAL.labels(event="register", outcome="conflict").inc()
        return jsonify({"error": "Username or email is already registered", "status": 409}), 409

    user = User(username=username, email=email)
    user.set_password(password)
    db.session.add(user)
    db.session.commit()

    session["user_id"] = user.id
    token = generate_token(user)
    AUTH_EVENTS_TOTAL.labels(event="register", outcome="success").inc()
    logger.info("user_registered", extra={"event": "user_registered", "user_id": user.id})

    return jsonify({"message": "Registration successful", "user": user.to_dict(), "token": token}), 201


@auth_bp.route("/login", methods=["POST"])
def login():
    from app import AUTH_EVENTS_TOTAL

    data = request.get_json(silent=True) or {}
    identifier = (data.get("username") or data.get("email") or "").strip()
    password = data.get("password") or ""

    if not identifier or not password:
        AUTH_EVENTS_TOTAL.labels(event="login", outcome="validation_error").inc()
        return jsonify({"error": "Username/email and password are required", "status": 400}), 400

    user = User.query.filter(
        or_(User.username == identifier, User.email == identifier.lower())
    ).first()

    if not user or not user.check_password(password):
        AUTH_EVENTS_TOTAL.labels(event="login", outcome="failed").inc()
        logger.warning("login_failed", extra={"event": "login_failed", "identifier": identifier})
        return jsonify({"error": "Invalid credentials", "status": 401}), 401

    session["user_id"] = user.id
    token = generate_token(user)
    AUTH_EVENTS_TOTAL.labels(event="login", outcome="success").inc()
    logger.info("user_logged_in", extra={"event": "user_logged_in", "user_id": user.id})

    return jsonify({"message": "Login successful", "user": user.to_dict(), "token": token}), 200


@auth_bp.route("/logout", methods=["POST"])
def logout():
    from app import AUTH_EVENTS_TOTAL

    user_id = session.pop("user_id", None)
    session.clear()
    AUTH_EVENTS_TOTAL.labels(event="logout", outcome="success").inc()
    logger.info("user_logged_out", extra={"event": "user_logged_out", "user_id": user_id})
    return jsonify({"message": "Logged out successfully"}), 200


@auth_bp.route("/me", methods=["GET"])
@login_required
def current_user():
    return jsonify({"user": g.current_user.to_dict()}), 200
