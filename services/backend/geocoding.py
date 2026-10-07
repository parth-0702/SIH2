"""User-triggered, cached place lookup for patient routing.

The default provider is OpenStreetMap Nominatim. Do not turn this into
autocomplete: its public usage policy requires end-user-triggered searches,
identifying User-Agent, caching, attribution, and at most one request/second.
The provider URL is configurable so production can move to a managed or
self-hosted geocoder without a software release.
"""
import json
import math
import threading
import time
from urllib.parse import urlencode
from urllib.request import Request, urlopen

import jwt

from config import (
    GEOCODING_BASE_URL, GEOCODING_COUNTRY_CODES, GEOCODING_USER_AGENT,
    SECRET_KEY,
)

_CACHE = {}
_CACHE_SECONDS = 7 * 24 * 60 * 60
_LOCK = threading.Lock()
_LAST_REQUEST = 0.0


class GeocodingError(RuntimeError):
    pass


def _normalise(value):
    return " ".join(str(value or "").strip().casefold().split())


def _signed_results(locations, query):
    results = []
    for location in locations:
        claims = {
            "purpose": "patient_geocode", "query": _normalise(query), **location,
            "exp": int(time.time()) + 30 * 60,
        }
        results.append({"display_name": location["display_name"], "token": jwt.encode(claims, SECRET_KEY, algorithm="HS256")})
    return results


def search_place(query, opener=urlopen):
    global _LAST_REQUEST
    cleaned = " ".join(str(query or "").strip().split())
    if len(cleaned) < 3 or len(cleaned) > 200:
        raise ValueError("Place / village must contain 3 to 200 characters")
    cache_key = (_normalise(cleaned), GEOCODING_COUNTRY_CODES)
    cached = _CACHE.get(cache_key)
    if cached and time.time() - cached[0] < _CACHE_SECONDS:
        return _signed_results(cached[1], cleaned)

    params = {"q": cleaned, "format": "jsonv2", "addressdetails": "1", "limit": "5"}
    if GEOCODING_COUNTRY_CODES:
        params["countrycodes"] = GEOCODING_COUNTRY_CODES
    request = Request(
        f"{GEOCODING_BASE_URL}/search?{urlencode(params)}",
        headers={"User-Agent": GEOCODING_USER_AGENT, "Accept": "application/json"},
    )
    try:
        with _LOCK:
            wait = 1.0 - (time.monotonic() - _LAST_REQUEST)
            if wait > 0:
                time.sleep(wait)
            with opener(request, timeout=8) as response:
                payload = json.loads(response.read().decode("utf-8"))
            _LAST_REQUEST = time.monotonic()
    except (OSError, TimeoutError, json.JSONDecodeError) as exc:
        raise GeocodingError("Place lookup is temporarily unavailable. Retry or contact the administrator.") from exc

    if not isinstance(payload, list):
        raise GeocodingError("Place lookup returned an invalid response")
    locations = []
    for item in payload[:5]:
        try:
            latitude, longitude = float(item["lat"]), float(item["lon"])
            place_id, display_name = str(item["place_id"]), str(item["display_name"]).strip()
        except (KeyError, TypeError, ValueError):
            continue
        if not display_name or not math.isfinite(latitude) or not math.isfinite(longitude) or not -90 <= latitude <= 90 or not -180 <= longitude <= 180:
            continue
        locations.append({
            "place_id": place_id,
            "display_name": display_name, "latitude": latitude, "longitude": longitude,
            "provider": "OpenStreetMap Nominatim",
        })
    _CACHE[cache_key] = (time.time(), locations)
    return _signed_results(locations, cleaned)


def resolve_place_token(token, query):
    try:
        claims = jwt.decode(token, SECRET_KEY, algorithms=["HS256"])
    except jwt.PyJWTError as exc:
        raise ValueError("The selected place has expired or is invalid. Search again.") from exc
    if claims.get("purpose") != "patient_geocode" or claims.get("query") != _normalise(query):
        raise ValueError("The selected place does not match the entered village. Search again.")
    return {
        "latitude": float(claims["latitude"]), "longitude": float(claims["longitude"]),
        "place_id": str(claims["place_id"]), "display_name": str(claims["display_name"]),
        "provider": str(claims["provider"]),
    }
