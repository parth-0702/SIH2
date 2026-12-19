"""Keep contact identity out of screening cases and publish it only on authorized paths."""
import uuid
import logging

from pymongo.errors import PyMongoError

from private_records import PrivateDataUnavailable, seal, unseal


FIELDS = (
    "patient_name", "patient_mobile", "patient_email", "patient_place",
    "patient_latitude", "patient_longitude", "geocoding_display_name", "geocoding_place_id",
)
REFERENCE = "identity_ref"
logger = logging.getLogger("netrascreen.case_identity")


def legacy_identity(case):
    return {field: case[field] for field in FIELDS if field in case}


def reference_filter(case):
    if REFERENCE in case:
        return {REFERENCE: case[REFERENCE]}
    return {REFERENCE: {"$exists": False}}


def write_identity(db, case_id, details):
    ref = uuid.uuid4().hex
    db.case_identities.insert_one({
        "_id": ref, "case_id": case_id,
        "payload": seal("case", f"{case_id}/{ref}", details),
    })
    return ref


def read_identity(db, case):
    ref = case.get(REFERENCE)
    if not ref:
        return legacy_identity(case)
    case_id = case["id"]
    identity = db.case_identities.find_one({"_id": ref, "case_id": case_id})
    if not identity:
        # An email edit may have replaced this version after the case was read.
        latest = db.cases.find_one({"id": case_id}, {REFERENCE: 1})
        new_ref = (latest or {}).get(REFERENCE)
        if new_ref and new_ref != ref:
            ref = new_ref
            identity = db.case_identities.find_one({"_id": ref, "case_id": case_id})
    if not identity:
        raise PrivateDataUnavailable("Patient identity record is missing")
    return unseal("case", f"{case_id}/{ref}", identity.get("payload"))


def with_identity(db, case):
    return {**case, **read_identity(db, case)}


def replace_identity(db, case, details, *, case_changes=None, guards=None):
    """Publish a new encrypted version and update consent in one case update."""
    case_id = case["id"]
    ref = write_identity(db, case_id, details)
    query = {"id": case_id, **reference_filter(case), **(guards or {})}
    result = db.cases.update_one(query, {
        "$set": {REFERENCE: ref, **(case_changes or {})},
        "$unset": {field: "" for field in FIELDS},
    })
    if not result.matched_count:
        db.case_identities.delete_one({"_id": ref})
        return False
    if case.get(REFERENCE):
        try:
            db.case_identities.delete_one({"_id": case[REFERENCE], "case_id": case_id})
        except PyMongoError:
            logger.warning("Could not remove the superseded encrypted identity record for case %s", case_id)
    return True
