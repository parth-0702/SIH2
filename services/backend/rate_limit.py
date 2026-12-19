"""Shared request counters for the public login and costly staff actions."""
from datetime import datetime, timezone
from time import time

from flask import jsonify
from pymongo import ReturnDocument
from pymongo.errors import DuplicateKeyError


def rate_limit(db, action, subject, limit, window_seconds):
    now = int(time())
    bucket = now // window_seconds
    reset_at = (bucket + 1) * window_seconds
    query = {"_id": f"{action}:{subject}:{bucket}"}
    update = {"$inc": {"count": 1}, "$setOnInsert": {
        "expires_at": datetime.fromtimestamp(reset_at, timezone.utc),
    }}
    try:
        result = db.request_limits.find_one_and_update(
            query, update, upsert=True, return_document=ReturnDocument.AFTER,
        )
    except DuplicateKeyError:
        # Another process created the bucket while this request was starting.
        result = db.request_limits.find_one_and_update(
            query, update, return_document=ReturnDocument.AFTER,
        )
    if result["count"] > limit:
        return jsonify(error="Too many requests. Try again later."), 429, {
            "Retry-After": str(reset_at - now),
        }
    return None
