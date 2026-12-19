"""Move legacy patient identity to encrypted storage in the configured MongoDB."""
import argparse
import json

from case_identity import FIELDS, REFERENCE, legacy_identity, read_identity, replace_identity
from db import get_db, init_db
from notifications import DELIVERY_FIELDS
from private_records import check_key, email_lookup_key, invitation_context, seal


def fields_present(fields):
    return {"$or": [{field: {"$exists": True}} for field in fields]}


def migrate(db, *, apply=False):
    cases = {**fields_present(FIELDS), "simulated": {"$nin": [1, True]}}
    accounts = {"role": "patient", "patient_email": {"$type": "string"}}
    invitations = {"email": {"$exists": True}}
    notifications = fields_present(DELIVERY_FIELDS)
    audit_attempts = {"key": {"$regex": r"^login:.*@"}}
    files = {"metadata.case_id": {"$type": "string"}, "metadata.original_path": {"$exists": True}}
    selections = {
        "cases": cases, "users": accounts, "patient_invitations": invitations,
        "notifications": notifications, "auth_attempts": audit_attempts, "fs.files": files,
    }
    if not apply:
        return {name: db[name].count_documents(query) for name, query in selections.items()}

    check_key()
    init_db(db)
    for case in db.cases.find(cases):
        identity = read_identity(db, case) if case.get(REFERENCE) else legacy_identity(case)
        if not replace_identity(db, case, identity):
            raise RuntimeError("A screening changed during migration. Retry with staff writes paused.")
    for account in db.users.find(accounts):
        patient_id = account["patient_id"]
        email = account["patient_email"]
        payload = seal("account", patient_id, {"patient_email": email, "name": account.get("name") or ""})
        db.users.update_one({"_id": account["_id"], "patient_email": email}, {
            "$set": {"patient_identity": payload, "patient_email_key": email_lookup_key(email)},
            "$unset": {"patient_email": "", "name": ""},
        })
    for row in db.patient_invitations.find(invitations):
        db.patient_invitations.update_one({"_id": row["_id"]}, {
            "$set": {"email_payload": seal("invitation", invitation_context(row), {"email": row["email"]})},
            "$unset": {"email": ""},
        })
    for row in db.notifications.find(notifications):
        payload = {field: row[field] for field in DELIVERY_FIELDS if field in row}
        db.notifications.update_one({"_id": row["_id"]}, {
            "$set": {"delivery_payload": seal("notification", row["id"], payload), "error": ""},
            "$unset": {field: "" for field in DELIVERY_FIELDS},
        })
    for row in db.auth_attempts.find(audit_attempts):
        prefix, email = row["key"].rsplit(":", 1)
        db.auth_attempts.update_one({"_id": row["_id"]}, {"$set": {"key": f"{prefix}:{email_lookup_key(email)}"}})
    for file in db["fs.files"].find(files):
        metadata = file["metadata"]
        filename = f"{metadata['case_id']}-{metadata['type']}"
        db["fs.files"].update_one({"_id": file["_id"]}, {
            "$set": {"filename": filename}, "$unset": {"metadata.original_path": ""},
        })
    return {name: db[name].count_documents(query) for name, query in selections.items()}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply-to", metavar="DATABASE", help="Apply only if this is the configured database name")
    args = parser.parse_args()
    db = get_db()
    if args.apply_to is not None and args.apply_to != db.name:
        parser.error("--apply-to does not match the configured database")
    counts = migrate(db, apply=args.apply_to is not None)
    print(json.dumps({"database": db.name, "remaining_legacy_records": counts}, indent=2))
    return int(args.apply_to is not None and any(counts.values()))


if __name__ == "__main__":
    raise SystemExit(main())
