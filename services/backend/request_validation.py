"""Shared HTTP input bounds. Endpoints own their domain-specific rules."""
import math
from flask import jsonify, request
from flask.json.provider import DefaultJSONProvider


def unique_object(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("Duplicate JSON property")
    return result


class RequestJSONProvider(DefaultJSONProvider):
    def loads(self, data, **kwargs):
        kwargs.setdefault("object_pairs_hook", unique_object)
        return super().loads(data, **kwargs)


def _valid(value, depth=0):
    if depth > 12:
        return False
    if isinstance(value, dict):
        return len(value) <= 256 and all(
            0 < len(k) <= 128 and not k.startswith("$") and "." not in k and _valid(k, depth + 1)
            and _valid(v, depth + 1) for k, v in value.items())
    if isinstance(value, list):
        return len(value) <= 2500 and all(_valid(v, depth + 1) for v in value)
    if isinstance(value, str):
        return len(value) <= 65536 and "\0" not in value and not any(0xD800 <= ord(c) <= 0xDFFF for c in value)
    if isinstance(value, float):
        return math.isfinite(value)
    return not isinstance(value, int) or -(2**63) <= value < 2**63


def validate_request():
    if not request.endpoint or not request.path.startswith("/api/") or request.method == "OPTIONS":
        return
    if len(request.query_string) > 8192 or any(
            len(request.args.getlist(k)) != 1 or len(k) > 100 or not _valid(v)
            for k, v in request.args.items()):
        return jsonify(error="Invalid query parameters"), 400
    if any(isinstance(v, str) and (len(v) > 512 or "\0" in v)
           for v in (request.view_args or {}).values()):
        return jsonify(error="Invalid path parameter"), 400
    if request.method in ("GET", "HEAD"):
        if request.content_length:
            return jsonify(error="Unexpected request body"), 400
        return
    if request.is_json:
        request.max_content_length = 1024 * 1024
        try:
            body = request.get_json(silent=True)
            if not isinstance(body, dict) or not _valid(body):
                return jsonify(error="Expected a valid JSON object"), 400
        except (RecursionError, UnicodeError):
            return jsonify(error="Invalid JSON"), 400
    elif request.mimetype in ("multipart/form-data", "application/x-www-form-urlencoded"):
        request.max_form_parts = 80
        if (set(request.form) & set(request.files)
                or any(len(values.getlist(k)) != 1 or len(k) > 128
                       for values in (request.form, request.files) for k in values)
                or any("\0" in v or len(v) > (450000 if k == "timeline" else 65536)
                       for k, v in request.form.items())):
            return jsonify(error="Invalid or duplicate form field"), 400
    elif request.content_length:
        return jsonify(error="Unsupported request format"), 415
