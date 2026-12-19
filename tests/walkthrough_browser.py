"""Run the doctor browser test against the verification runner's disposable stack."""
import contextlib
import io
import os
import subprocess
import threading

from PIL import Image
from werkzeug.serving import make_server

from mongo_integration_test import TestMongoIntegration


def main():
    if not os.environ.get("TEST_MONGODB_URI", "").startswith("mongodb://127.0.0.1:"):
        raise RuntimeError("Use scripts/verify.py --browser with a local test server")
    from app import app
    from geocoding import _signed_results

    with contextlib.ExitStack() as stack:
        stack.callback(TestMongoIntegration.doClassCleanups)
        TestMongoIntegration.setUpClass()
        server = make_server("127.0.0.1", 0, app, threaded=True)
        stack.callback(server.server_close)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        stack.callback(server.shutdown)
        # A solid colour card makes the measured mouth region unambiguous.
        card = io.BytesIO()
        Image.new("RGB", (320, 320), (190, 160, 130)).save(card, "PNG")
        card.seek(0)
        result = TestMongoIntegration.client.post("/api/doc/profile/photo",
            headers={"Authorization": "Bearer " + TestMongoIntegration.doc_token},
            data={"photo": (card, "card.png", "image/png")})
        assert result.status_code == 200
        place = _signed_results([{"place_id": "test", "display_name": "Hyderabad Rural, India",
            "latitude": 17.385, "longitude": 78.4867, "provider": "test"}], "Hyderabad Rural")[0]
        subprocess.run(["node", "tests/walkthrough-browser.cjs"], check=True, timeout=130, env={
            **os.environ, "VITE_API_TARGET": f"http://127.0.0.1:{server.server_port}",
            "TEST_DOCTOR": TestMongoIntegration.doc_token,
            "TEST_WORKER": TestMongoIntegration.hw_token, "TEST_PLACE": place["token"],
        })


if __name__ == "__main__":
    main()
