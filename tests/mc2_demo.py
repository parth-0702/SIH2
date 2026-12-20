"""Local-only Flask test client. Use real saved ML responses with an isolated doctor queue."""
import base64
import hashlib
import io
import json
import os
from pathlib import Path
import secrets
import sys
from unittest.mock import patch
import mongomock
from mongomock.gridfs import enable_gridfs_integration

root = Path(__file__).resolve().parents[1]
channel = sys.stdout
sys.stdout = sys.stderr
sys.path.insert(0, str(root/"services/backend"))
os.environ.update(MONGODB_URI="", SECRET_KEY=secrets.token_hex(32), ENVIRONMENT="development",
                  NOTIFICATIONS_ENABLED="false", SMTP_HOST="", SENDGRID_API_KEY="", RAG_ENABLED="false")
import app as server
from auth import make_token
from db import init_db, set_test_db
from model_service import _validate_prediction

out = root/"tmp/mc2"


def main():
    enable_gridfs_integration()
    db = mongomock.MongoClient().mc2
    set_test_db(db)
    init_db(db)
    for uid, role, name in [(1,"health_worker","Demo worker"),(2,"doctor","Dr Demo"),(3,"doctor","Dr Remote")]:
        db.users.insert_one(dict(id=uid, role=role, username="demo"+str(uid), name=name,
                                 latitude=17.4 if uid!=3 else 18, longitude=78.4, place_name="Demo clinic"))
    client = server.app.test_client()
    token = make_token(2,"doctor")
    headers = {"Authorization":"Bearer "+token}
    place = dict(latitude=17.401,longitude=78.4,provider="fixture",place_id="demo",display_name="Demo clinic")
    for path in sorted(out.glob("IDRiD_*.json")):
        item = json.loads(path.read_text())
        pred = item["prediction"]
        if pred["confidence"] >= .6 or pred["predictedClass"] >= 3:
            continue
        base = Path(os.environ.get("IDRID_DATASET_ROOT") or root) if item["image"].startswith("1. Original Images") else root
        photo = (base/item["image"]).read_bytes()
        def replay(data):
            assert hashlib.sha256(data).hexdigest() == item["sha256"]
            return _validate_prediction(pred)
        with patch.object(server,"model_predict",replay), patch.object(server,"resolve_place_token",return_value=place), patch.object(server,"notify_case_received"):
            response = client.post("/api/hw/submit",headers={"Authorization":"Bearer "+make_token(1,"health_worker")},
                                   data=dict(patient_name="MC2 Demo", patient_mobile="0000000000", patient_age="45",
                                             patient_place="Demo clinic", consent="true", photo=(io.BytesIO(photo),"scan.jpg")))
        if response.status_code==422:
            continue
        assert response.status_code==201, response.data[:300]
        case = response.json
        assert case["urgent"] and case["uncertain_eyes"] and not case["severity_priority"]
        queue = client.get("/api/doc/cases",headers=headers).json
        assert queue["pending_count"]==1 and queue["cases"][0]["id"]==case["id"]
        assert db.case_events.find_one({"case_id":case["id"],"event_type":"uncertainty_review"})
        assert client.get("/api/doc/cases",headers={"Authorization":"Bearer "+make_token(3,"doctor")}).json["pending_count"]==0
        proof = dict(image=path.stem, confidence=pred["confidence"], raw=pred["rawConfidence"],
                     grade=pred["predictedClass"], checkpoint=pred["checkpointSha256"], status=case["status"],
                     priority=bool(case["urgent"]), reasons=case["uncertainty"]["reasons"],doctor=case["doctor_name"])
        (out/"routing.json").write_text(json.dumps(proof,indent=2))
        print(json.dumps(proof), file=sys.stderr)
        break
    else:
        raise RuntimeError("No eligible demo scan")
    if "--browser" in sys.argv:
        print(json.dumps(dict(token=token)),file=channel,flush=True)
        for line in sys.stdin:
            request = json.loads(line)
            assert request["url"].startswith("/api/")
            auth = {"Authorization": request["auth"]}
            if request.get("body") is not None:
                assert request["url"].endswith(("/generate-ai-draft?plan=single&source=guidelines", "/exercise-options"))
                with patch("care_rag._provider_generate", side_effect=AssertionError("Local only")):
                    result = client.post(request["url"], headers=auth, json=request["body"])
            else:
                result = client.get(request["url"], headers=auth)
            print(json.dumps(dict(status=result.status_code,contentType=result.content_type,
                                  body=base64.b64encode(result.data).decode())),file=channel,flush=True)


if __name__ == "__main__":
    main()
