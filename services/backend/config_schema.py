"""Strict validation for versioned, database-owned patient configuration."""
import json
from pathlib import Path

from jsonschema import Draft202012Validator

SCHEMA_PATH = Path(__file__).parent / "seed" / "care_template_schema.json"
SCHEMA = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
Draft202012Validator.check_schema(SCHEMA)
VALIDATOR = Draft202012Validator(SCHEMA)


def validate_config(config):
    """Return field-level errors; an empty dict means the config is valid."""
    errors = {}
    for problem in sorted(VALIDATOR.iter_errors(config), key=lambda e: list(map(str, e.absolute_path))):
        path = ".".join(str(part) for part in problem.absolute_path) or "config"
        errors.setdefault(path, []).append(problem.message)
    return errors


def validate_template(template):
    errors = validate_config(template.get("config"))
    key = template.get("key")
    if not isinstance(key, str) or not 1 <= len(key) <= 100:
        errors.setdefault("key", []).append("A key of 1-100 characters is required")
    scope = template.get("scope")
    if scope not in ("global", "grade", "profile"):
        errors.setdefault("scope", []).append("Choose global, grade, or profile")
    grade = template.get("grade")
    if scope == "grade" and (type(grade) is not int or not 0 <= grade <= 4):
        errors.setdefault("grade", []).append("Grade templates require a doctor grade from 0 to 4")
    elif scope != "grade" and grade is not None:
        errors.setdefault("grade", []).append("Only grade templates may set grade")
    tag = template.get("profile_tag")
    if scope == "profile" and (not isinstance(tag, str) or not 1 <= len(tag) <= 100):
        errors.setdefault("profile_tag", []).append("Profile templates require a profile tag")
    elif scope != "profile" and tag is not None:
        errors.setdefault("profile_tag", []).append("Only profile templates may set profile_tag")
    if template.get("clinically_validated") is not False and template.get("clinically_validated") is not True:
        errors.setdefault("clinically_validated", []).append("A boolean is required")
    if not isinstance(template.get("source"), str) or len(template["source"]) > 2000:
        errors.setdefault("source", []).append("Source must be text up to 2000 characters")
    return errors
