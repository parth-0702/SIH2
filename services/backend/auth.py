"""
auth.py — JWT authentication and role-based access control backed by MongoDB.
"""
import jwt
import datetime
from functools import wraps
from flask import request, jsonify, g
from config import SECRET_KEY, JWT_ALGORITHM, JWT_EXPIRY_HOURS
from db import get_db, doc_to_dict
from rate_limit import rate_limit
from private_records import patient_account_identity


def make_token(user_id: int, role: str, session_version: int = 0) -> str:
    """Generate a signed JWT token containing user_id in 'sub' and role."""
    payload = {
        "sub": str(user_id),
        "role": role,
        "session_version": session_version,
        "exp": datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(hours=JWT_EXPIRY_HOURS),
    }
    return jwt.encode(payload, SECRET_KEY, algorithm=JWT_ALGORITHM)


def decode_token(token: str) -> dict:
    """Decode and verify a signed JWT token using SECRET_KEY."""
    return jwt.decode(token, SECRET_KEY, algorithms=[JWT_ALGORITHM],
                      options={"require": ["exp", "sub", "role"]})


def _get_token() -> str | None:
    """Extract bearer token from Authorization header or cookie fallback."""
    auth = request.headers.get("Authorization", "")
    if auth.startswith("Bearer "):
        return auth[7:].strip()
    return request.cookies.get("netra_token")


def login_required(f):
    """Ensure the incoming request has a valid JWT and load user from MongoDB."""
    @wraps(f)
    def decorated(*args, **kwargs):
        token = _get_token()
        if not token:
            return jsonify({"error": "Authentication required"}), 401
        try:
            payload = decode_token(token)
            sub = payload.get("sub")
            if sub is None:
                return jsonify({"error": "Invalid token"}), 401
            user_id = int(sub)
        except jwt.ExpiredSignatureError:
            return jsonify({"error": "Token expired"}), 401
        except (jwt.InvalidTokenError, ValueError, KeyError, TypeError):
            return jsonify({"error": "Invalid token"}), 401

        db = get_db()
        user = db.users.find_one(
            {"id": user_id},
            {"password": 0, "_id": 0}
        )
        if not user:
            return jsonify({"error": "User not found"}), 401

        if (payload["role"] != user.get("role") or
                payload.get("session_version", 0) != user.get("session_version", 0)):
            return jsonify({"error": "Session expired"}), 401
        if user.get("role") == "patient":
            user.update(patient_account_identity(user))
            user.pop("patient_identity", None)
            user.pop("patient_email_key", None)
        g.user = doc_to_dict(user)
        return f(*args, **kwargs)
    return decorated


def role_required(*roles, limit=None):
    """Enforce that the authenticated user possesses one of the allowed roles."""
    def decorator(f):
        @wraps(f)
        @login_required
        def decorated(*args, **kwargs):
            if g.user.get("role") not in roles:
                return jsonify({"error": "Forbidden"}), 403
            if limit is not None:
                limited = rate_limit(get_db(), request.endpoint, g.user["id"], limit, 60)
                if limited is not None:
                    return limited
            return f(*args, **kwargs)
        return decorated
    return decorator
