"""
auth.py — JWT generation and verification helpers.
"""
import jwt
import datetime
from functools import wraps
from flask import request, jsonify, g
from config import SECRET_KEY, JWT_ALGORITHM, JWT_EXPIRY_HOURS
from db import db


def make_token(user_id: int, role: str) -> str:
    payload = {
        "sub": str(user_id),   # PyJWT >=2.x requires sub to be a string
        "role": role,
        "exp": datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(hours=JWT_EXPIRY_HOURS),
    }
    return jwt.encode(payload, SECRET_KEY, algorithm=JWT_ALGORITHM)


def decode_token(token: str) -> dict:
    return jwt.decode(token, SECRET_KEY, algorithms=[JWT_ALGORITHM])


def _get_token() -> str | None:
    auth = request.headers.get("Authorization", "")
    if auth.startswith("Bearer "):
        return auth[7:]
    # Also accept from cookie
    return request.cookies.get("netra_token")


def login_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        token = _get_token()
        if not token:
            return jsonify({"error": "Authentication required"}), 401
        try:
            payload = decode_token(token)
        except jwt.ExpiredSignatureError:
            return jsonify({"error": "Token expired"}), 401
        except (jwt.InvalidTokenError, ValueError, KeyError, TypeError):
            return jsonify({"error": "Invalid token"}), 401
        # Load user from DB
        with db() as conn:
            user = conn.execute(
                "SELECT id, name, username, role, place_name, latitude, longitude, city, region, specialty, contact_phone FROM users WHERE id = ?", (payload.get("sub"),)
            ).fetchone()
        if not user:
            return jsonify({"error": "User not found"}), 401
        g.user = dict(user)
        return f(*args, **kwargs)
    return decorated


def role_required(*roles):
    def decorator(f):
        @wraps(f)
        @login_required
        def decorated(*args, **kwargs):
            if g.user["role"] not in roles:
                return jsonify({"error": "Forbidden"}), 403
            return f(*args, **kwargs)
        return decorated
    return decorator
