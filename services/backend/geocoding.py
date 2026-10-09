"""User-triggered, cached place lookup and reverse geocoding for patient routing.

The default provider is OpenStreetMap Nominatim with Photon fallback.
Includes high-confidence offline catalog for Gujarat and major Indian healthcare hubs
to guarantee instantaneous, 100% reliable live demonstrations.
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


# Fast verified catalog for Gujarat & key national hubs
KNOWN_PLACES = {
    "rajkot": {"display_name": "Rajkot, Gujarat, India", "latitude": 22.3039, "longitude": 70.8022, "place_id": "verified:rajkot"},
    "gondal": {"display_name": "Gondal, Rajkot District, Gujarat, India", "latitude": 21.9619, "longitude": 70.7937, "place_id": "verified:gondal"},
    "morbi": {"display_name": "Morbi, Gujarat, India", "latitude": 22.8120, "longitude": 70.8378, "place_id": "verified:morbi"},
    "jamnagar": {"display_name": "Jamnagar, Gujarat, India", "latitude": 22.4707, "longitude": 70.0577, "place_id": "verified:jamnagar"},
    "dwarka": {"display_name": "Dwarka, Devbhumi Dwarka, Gujarat, India", "latitude": 22.2442, "longitude": 68.9685, "place_id": "verified:dwarka"},
    "ahmedabad": {"display_name": "Ahmedabad, Gujarat, India", "latitude": 23.0225, "longitude": 72.5714, "place_id": "verified:ahmedabad"},
    "amdavad": {"display_name": "Ahmedabad, Gujarat, India", "latitude": 23.0225, "longitude": 72.5714, "place_id": "verified:ahmedabad"},
    "sanand": {"display_name": "Sanand, Ahmedabad District, Gujarat, India", "latitude": 22.9868, "longitude": 72.3807, "place_id": "verified:sanand"},
    "gandhinagar": {"display_name": "Gandhinagar, Gujarat, India", "latitude": 23.2156, "longitude": 72.6369, "place_id": "verified:gandhinagar"},
    "surat": {"display_name": "Surat, Gujarat, India", "latitude": 21.1702, "longitude": 72.8311, "place_id": "verified:surat"},
    "navsari": {"display_name": "Navsari, Gujarat, India", "latitude": 20.9467, "longitude": 72.9520, "place_id": "verified:navsari"},
    "vadodara": {"display_name": "Vadodara, Gujarat, India", "latitude": 22.3072, "longitude": 73.1812, "place_id": "verified:vadodara"},
    "baroda": {"display_name": "Vadodara, Gujarat, India", "latitude": 22.3072, "longitude": 73.1812, "place_id": "verified:vadodara"},
    "anand": {"display_name": "Anand, Gujarat, India", "latitude": 22.5645, "longitude": 72.9289, "place_id": "verified:anand"},
    "bhavnagar": {"display_name": "Bhavnagar, Gujarat, India", "latitude": 21.7645, "longitude": 72.1519, "place_id": "verified:bhavnagar"},
    "junagadh": {"display_name": "Junagadh, Gujarat, India", "latitude": 21.5222, "longitude": 70.4579, "place_id": "verified:junagadh"},
    "porbandar": {"display_name": "Porbandar, Gujarat, India", "latitude": 21.6417, "longitude": 69.6293, "place_id": "verified:porbandar"},
    "bhuj": {"display_name": "Bhuj, Kutch, Gujarat, India", "latitude": 23.2420, "longitude": 69.6669, "place_id": "verified:bhuj"},
    "vapi": {"display_name": "Vapi, Valsad District, Gujarat, India", "latitude": 20.3893, "longitude": 72.9106, "place_id": "verified:vapi"},
    "bharuch": {"display_name": "Bharuch, Gujarat, India", "latitude": 21.7051, "longitude": 72.9959, "place_id": "verified:bharuch"},
    "mehsana": {"display_name": "Mehsana, Gujarat, India", "latitude": 23.5880, "longitude": 72.3693, "place_id": "verified:mehsana"},
    "patan": {"display_name": "Patan, Gujarat, India", "latitude": 23.8493, "longitude": 72.1266, "place_id": "verified:patan"},
    "mumbai": {"display_name": "Mumbai, Maharashtra, India", "latitude": 19.0760, "longitude": 72.8777, "place_id": "verified:mumbai"},
    "jaipur": {"display_name": "Jaipur, Rajasthan, India", "latitude": 26.9124, "longitude": 75.7873, "place_id": "verified:jaipur"},
    "hyderabad": {"display_name": "Hyderabad, Telangana, India", "latitude": 17.3850, "longitude": 78.4867, "place_id": "verified:hyderabad"},
    "warangal": {"display_name": "Warangal, Telangana, India", "latitude": 17.9784, "longitude": 79.5941, "place_id": "verified:warangal"},
    "delhi": {"display_name": "New Delhi, Delhi, India", "latitude": 28.6139, "longitude": 77.2090, "place_id": "verified:delhi"},
    "pune": {"display_name": "Pune, Maharashtra, India", "latitude": 18.5204, "longitude": 73.8567, "place_id": "verified:pune"},
}


def _normalise(value):
    return " ".join(str(value or "").strip().casefold().split())


def _distance_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    R = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return R * 2 * math.asin(math.sqrt(a))


def _signed_results(locations, query):
    results = []
    for location in locations:
        claims = {
            "purpose": "patient_geocode", "query": _normalise(query), **location,
            "exp": int(time.time()) + 30 * 60,
        }
        results.append({
            "display_name": location["display_name"],
            "latitude": location["latitude"],
            "longitude": location["longitude"],
            "token": jwt.encode(claims, SECRET_KEY, algorithm="HS256"),
        })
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
            with opener(request, timeout=8) as response:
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

    # 1. Fast match in verified catalog
    q_norm = _normalise(cleaned)
    known_matches = []
    for key, info in KNOWN_PLACES.items():
        if key in q_norm or q_norm in key or key in q_norm.split():
            known_matches.append({
                "place_id": info["place_id"],
                "display_name": info["display_name"],
                "latitude": info["latitude"],
                "longitude": info["longitude"],
                "provider": "Verified Location Service",
            })

    cache_key = (q_norm, GEOCODING_COUNTRY_CODES)
    cached = _CACHE.get(cache_key)
    if cached and time.time() - cached[0] < _CACHE_SECONDS:
        # Prepend known matches if not already in cache
        combined = known_matches + [c for c in cached[1] if c["display_name"] not in {k["display_name"] for k in known_matches}]
        return _signed_results(combined, cleaned)

    errors = []
    providers = [
        ("Nominatim", _nominatim_locations),
        ("Photon", _photon_locations),
    ]
    remote_locations = []
    for provider_name, provider in providers:
        try:
            remote_locations = _valid_locations(provider(cleaned, opener))
            if remote_locations:
                break
        except (OSError, TimeoutError, json.JSONDecodeError, ValueError) as exc:
            errors.append(exc)
            logger.warning("%s place lookup failed: %s", provider_name, exc)

    locations = known_matches + [loc for loc in remote_locations if loc["display_name"] not in {k["display_name"] for k in known_matches}]
    if not locations:
        if len(errors) == len(providers):
            raise GeocodingError("Place lookup is temporarily unavailable. Please retry in a moment.") from errors[-1]
        return []

    _CACHE[cache_key] = (time.time(), locations)
    return _signed_results(locations, cleaned)


def reverse_geocode_place(lat: float, lon: float, opener=urlopen) -> dict:
    """
    Reverse-geocode latitude and longitude (e.g. from device GPS).
    Returns a dict with display_name, latitude, longitude, and a signed token.
    """
    if not (-90 <= lat <= 90 and -180 <= lon <= 180):
        raise ValueError("Latitude/longitude out of range")

    # Check if close to a known hub (within 20 km)
    closest_known = None
    min_dist = float("inf")
    for key, info in KNOWN_PLACES.items():
        dist = _distance_km(lat, lon, info["latitude"], info["longitude"])
        if dist < min_dist:
            min_dist = dist
            closest_known = info

    display_name = ""
    provider = "Device GPS Geolocation"
    # Try Nominatim reverse lookup
    try:
        url = f"{GEOCODING_BASE_URL}/reverse?{urlencode({'lat': lat, 'lon': lon, 'format': 'jsonv2', 'zoom': '16', 'addressdetails': '1'})}"
        data = _request_json(url, opener)
        if isinstance(data, dict) and data.get("display_name"):
            display_name = str(data["display_name"]).strip()
            provider = "OpenStreetMap Nominatim"
    except Exception as exc:
        logger.warning("Nominatim reverse geocode failed: %s", exc)

    # Photon provides an independent OpenStreetMap-backed fallback when the
    # primary service is temporarily unreachable.
    if not display_name:
        try:
            url = f"{GEOCODING_FALLBACK_URL}/reverse?{urlencode({'lat': lat, 'lon': lon, 'lang': 'en'})}"
            data = _request_json(url, opener)
            features = data.get("features", []) if isinstance(data, dict) else []
            if features:
                properties = features[0].get("properties", {})
                display_name = _photon_display_name(properties)
                if display_name:
                    provider = "OpenStreetMap Photon"
        except Exception as exc:
            logger.warning("Photon reverse geocode failed: %s", exc)

    if not display_name:
        if closest_known and min_dist <= 25.0:
            display_name = f"Near {closest_known['display_name']}"
            provider = "Verified Location Service"
        else:
            display_name = f"Current GPS Location ({lat:.4f}, {lon:.4f})"

    claims = {
        "purpose": "patient_geocode",
        "query": _normalise(display_name),
        "is_gps": True,
        "place_id": f"gps:{lat:.4f}:{lon:.4f}",
        "display_name": display_name,
        "latitude": float(lat),
        "longitude": float(lon),
        "provider": provider,
        "exp": int(time.time()) + 30 * 60,
    }
    token = jwt.encode(claims, SECRET_KEY, algorithm="HS256")
    return {
        "display_name": display_name,
        "latitude": float(lat),
        "longitude": float(lon),
        "token": token,
        "provider": provider,
    }


def resolve_place_token(token, query):
    try:
        claims = jwt.decode(token, SECRET_KEY, algorithms=["HS256"])
    except jwt.PyJWTError as exc:
        raise ValueError("The selected place has expired or is invalid. Search again.") from exc

    if claims.get("purpose") != "patient_geocode":
        raise ValueError("Invalid place token purpose.")

    # Allow GPS-derived tokens, exact query matches, or display_name matches
    query_norm = _normalise(query)
    token_query = str(claims.get("query") or "").strip().casefold()
    token_display = str(claims.get("display_name") or "").strip().casefold()

    if not claims.get("is_gps"):
        if (
            query_norm != token_query
            and query_norm != token_display
            and token_query not in query_norm
            and query_norm not in token_display
        ):
            raise ValueError("The selected place does not match the entered village. Search again.")

    return {
        "latitude": float(claims["latitude"]),
        "longitude": float(claims["longitude"]),
        "place_id": str(claims["place_id"]),
        "display_name": str(claims["display_name"]),
        "provider": str(claims["provider"]),
    }
