"""Place lookup, signed selection, and cache contracts."""
import io
import json
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "services" / "backend"))

import geocoding


class Response:
    def __init__(self, payload):
        self.payload = payload

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False

    def read(self):
        return json.dumps(self.payload).encode("utf-8")


class GeocodingTest(unittest.TestCase):
    def setUp(self):
        geocoding._CACHE.clear()
        geocoding._LAST_REQUEST = 0

    def test_search_returns_signed_selection_without_exposing_coordinates(self):
        calls = []
        def opener(request, timeout):
            calls.append((request, timeout))
            return Response([{"place_id": 123, "display_name": "Example Village, Telangana, India", "lat": "17.25", "lon": "78.5"}])
        result = geocoding.search_place("Example Village, Telangana", opener=opener)
        self.assertEqual(len(calls), 1)
        self.assertEqual(set(result[0]), {"display_name", "token"})
        resolved = geocoding.resolve_place_token(result[0]["token"], "Example Village, Telangana")
        self.assertEqual((resolved["latitude"], resolved["longitude"]), (17.25, 78.5))
        with self.assertRaises(ValueError):
            geocoding.resolve_place_token(result[0]["token"], "Different Village")

    def test_repeated_query_uses_cache(self):
        count = 0
        def opener(_request, timeout):
            nonlocal count
            count += 1
            return Response([{"place_id": 1, "display_name": "Cached Village", "lat": "1", "lon": "2"}])
        geocoding.search_place("Cached Village", opener=opener)
        geocoding.search_place(" cached   village ", opener=opener)
        self.assertEqual(count, 1)

    def test_photon_fallback_when_nominatim_is_unavailable(self):
        # Use a place name that is not in KNOWN_PLACES so only the remote fallback applies.
        query = "Unlisted Test Village Gujarat"
        def opener(request, timeout):
            if "nominatim" in request.full_url:
                raise OSError("primary unavailable")
            return Response({
                "features": [{
                    "geometry": {"coordinates": [69.6669, 23.2419]},
                    "properties": {
                        "osm_id": 123, "osm_type": "N", "name": "Unlisted Test Village",
                        "state": "Gujarat", "country": "India", "countrycode": "IN",
                    },
                }],
            })

        result = geocoding.search_place(query, opener=opener)
        self.assertEqual(len(result), 1)
        self.assertEqual(set(result[0]), {"display_name", "token"})
        resolved = geocoding.resolve_place_token(result[0]["token"], query)
        self.assertEqual(resolved["provider"], "OpenStreetMap Photon")
        self.assertAlmostEqual(resolved["latitude"], 23.2419)

    def test_reverse_geocode_hides_coordinates_in_response(self):
        def opener(request, timeout):
            if "nominatim" in request.full_url:
                return Response({
                    "display_name": "Gondal, Rajkot District, Gujarat, India",
                    "lat": "21.9619",
                    "lon": "70.7937",
                })
            raise OSError("unexpected fallback")

        result = geocoding.reverse_geocode_place(21.9619, 70.7937, opener=opener)
        self.assertEqual(set(result), {"display_name", "token", "provider"})
        self.assertNotIn("latitude", result)
        self.assertNotIn("longitude", result)
        resolved = geocoding.resolve_place_token(result["token"], result["display_name"])
        self.assertAlmostEqual(resolved["latitude"], 21.9619)
        self.assertAlmostEqual(resolved["longitude"], 70.7937)


if __name__ == "__main__":
    unittest.main()
