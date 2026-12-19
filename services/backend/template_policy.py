"""Keep the local follow-up demonstration separate from clinical approval."""
import json
import os
from pathlib import Path
from urllib.parse import urlsplit

from config_schema import validate_config

SEED_SOURCE = "Netra-Screen seed scaffold (edit seed JSON and re-run seed to change defaults)"
_EXAMPLES = {item["grade"]: item for item in json.loads(
    (Path(__file__).parent / "seed/care_templates.json").read_text(encoding="utf-8"))
    if item["scope"] == "grade"}


def demo_enabled():
    uri = urlsplit(os.getenv("MONGODB_URI", ""))
    return (os.getenv("NETRA_DEMO_TEMPLATES") == "1"
            and os.getenv("ENVIRONMENT") == "development" and not os.getenv("RENDER")
            and os.getenv("MONGODB_DB_NAME") == "netrascreen_team_demo"
            and uri.scheme == "mongodb" and "," not in uri.netloc
            and uri.hostname in {"localhost", "127.0.0.1", "::1"})


def approved(template):
    return bool(template and template.get("status") == "active"
                and template.get("clinically_validated") is True
                and template.get("source") != SEED_SOURCE
                and not validate_config(template.get("config")))


def grade_settings(db, grade):
    if type(grade) is not int or grade not in _EXAMPLES:
        return None
    active = db.care_templates.find_one({"scope": "grade", "grade": grade, "status": "active"})
    if active:
        return active if approved(active) else None
    if demo_enabled():
        # Use only the packaged follow-up offsets. No database draft is eligible.
        return {**_EXAMPLES[grade], "id": "demo-grade-" + str(grade), "demo_only": True}
    return None
