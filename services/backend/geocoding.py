"""User-triggered, cached place lookup for patient routing.

The default provider is OpenStreetMap Nominatim. Do not turn this into
autocomplete: its public usage policy requires end-user-triggered searches,
identifying User-Agent, caching, attribution, and at most one request/second.
The provider URL is configurable so production can move to a managed or
self-hosted geocoder without a software release.
"""
import json
import logging
import math
import threading
import time
from urllib.parse import urlencode
from urllib.request import Request, urlopen

import jwt

from config import (
    GEOCODING_BASE_URL, GEOCODING_COUNTRY_CODES, GEOCODING_FALLBACK_URL,
    GEOCODING_USER_AGENT,
    SECRET_KEY,
)

_CACHE = {}
_CACHE_SECONDS = 7 * 24 * 60 * 60
_LOCK = threading.Lock()
_LAST_REQUEST = 0.0
logger = logging.getLogger("netrascreen.geocoding")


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


def _request_json(url, opener):
    global _LAST_REQUEST
    request = Request(
        url,
        headers={
            "User-Agent": GEOCODING_USER_AGENT,
            "Referer": "https://netrascreen.vercel.app/",
            "Accept": "application/json",
            "Accept-Language": "en",
        },
    )
    with _LOCK:
        wait = 1.0 - (time.monotonic() - _LAST_REQUEST)
        if wait > 0:
            time.sleep(wait)
        try:
            with opener(request, timeout=10) as response:
                return json.loads(response.read().decode("utf-8"))
        finally:
            _LAST_REQUEST = time.monotonic()


def _nominatim_locations(cleaned, opener):
    params = {"q": cleaned, "format": "jsonv2", "addressdetails": "1", "limit": "5"}
    if GEOCODING_COUNTRY_CODES:
        params["countrycodes"] = GEOCODING_COUNTRY_CODES
    payload = _request_json(f"{GEOCODING_BASE_URL}/search?{urlencode(params)}", opener)
    if not isinstance(payload, list):
        raise ValueError("Nominatim returned an invalid response")
    locations = []
    for item in payload[:5]:
        try:
            locations.append({
                "place_id": str(item["place_id"]),
                "display_name": str(item["display_name"]).strip(),
                "latitude": float(item["lat"]),
                "longitude": float(item["lon"]),
                "provider": "OpenStreetMap Nominatim",
            })
        except (KeyError, TypeError, ValueError):
            continue
    return locations


def _photon_display_name(properties):
    parts = []
    for key in ("name", "street", "district", "city", "county", "state", "country"):
        value = str(properties.get(key) or "").strip()
        if value and value.casefold() not in {part.casefold() for part in parts}:
            parts.append(value)
    return ", ".join(parts)


def _photon_locations(cleaned, opener):
    query = cleaned
    if GEOCODING_COUNTRY_CODES == "in" and "india" not in cleaned.casefold():
        query = f"{cleaned}, India"
    payload = _request_json(
        f"{GEOCODING_FALLBACK_URL}/api/?{urlencode({'q': query, 'limit': '5', 'lang': 'en'})}",
        opener,
    )
    if not isinstance(payload, dict) or not isinstance(payload.get("features"), list):
        raise ValueError("Photon returned an invalid response")
    locations = []
    for feature in payload["features"][:5]:
        try:
            properties = feature["properties"]
            longitude, latitude = feature["geometry"]["coordinates"][:2]
            country_code = str(properties.get("countrycode") or "").casefold()
            if GEOCODING_COUNTRY_CODES and country_code and country_code not in GEOCODING_COUNTRY_CODES.split(","):
                continue
            display_name = _photon_display_name(properties)
            osm_id = properties.get("osm_id")
            osm_type = properties.get("osm_type", "place")
            locations.append({
                "place_id": f"photon:{osm_type}:{osm_id}",
                "display_name": display_name,
                "latitude": float(latitude),
                "longitude": float(longitude),
                "provider": "OpenStreetMap Photon",
            })
        except (KeyError, TypeError, ValueError, IndexError):
            continue
    return locations


def _valid_locations(locations):
    return [
        location for location in locations
        if location["display_name"]
        and math.isfinite(location["latitude"])
        and math.isfinite(location["longitude"])
        and -90 <= location["latitude"] <= 90
        and -180 <= location["longitude"] <= 180
    ]


def search_place(query, opener=urlopen):
    cleaned = " ".join(str(query or "").strip().split())
    if len(cleaned) < 3 or len(cleaned) > 200:
        raise ValueError("Place / village must contain 3 to 200 characters")
    cache_key = (_normalise(cleaned), GEOCODING_COUNTRY_CODES)
    cached = _CACHE.get(cache_key)
    if cached and time.time() - cached[0] < _CACHE_SECONDS:
        return _signed_results(cached[1], cleaned)

    errors = []
    providers = [
        ("Nominatim", _nominatim_locations),
        ("Photon", _photon_locations),
    ]
    locations = []
    for provider_name, provider in providers:
        try:
            locations = _valid_locations(provider(cleaned, opener))
            if locations:
                break
        except (OSError, TimeoutError, json.JSONDecodeError, ValueError) as exc:
            errors.append(exc)
            logger.warning("%s place lookup failed: %s", provider_name, exc)
    if not locations and len(errors) == len(providers):
        raise GeocodingError("Place lookup is temporarily unavailable. Please retry in a moment.") from errors[-1]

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
