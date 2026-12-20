"""
db.py — MongoDB database driver and index management for Netra-Screen.
Replaces all SQLite dependencies with official pymongo Atlas connectivity.
"""
import logging
import datetime
from typing import Optional, Any, Dict
from pymongo import MongoClient, ASCENDING, DESCENDING
from pymongo.database import Database
from config import MONGODB_URI, MONGODB_DB_NAME, IS_PRODUCTION

logger = logging.getLogger("netrascreen.db")

_client: Optional[MongoClient] = None
_test_db: Optional[Database] = None


def get_client() -> MongoClient:
    """Return the singleton MongoClient or create one if not yet initialized."""
    global _client
    if _client is not None:
        return _client

    if not MONGODB_URI:
        error_msg = (
            "FATAL: MONGODB_URI is not set. Netra-Screen requires a valid MongoDB connection string. "
            "Configure MONGODB_URI in your environment settings (e.g. Render Dashboard or .env)."
        )
        logger.critical(error_msg)
        raise RuntimeError(error_msg)

    # Establish connection with bounded timeouts
    _client = MongoClient(
        MONGODB_URI,
        serverSelectionTimeoutMS=5000,
        connectTimeoutMS=5000,
        socketTimeoutMS=10000,
        retryWrites=True,
    )
    return _client


def get_db() -> Database:
    """Return the active MongoDB database instance."""
    global _test_db
    if _test_db is not None:
        return _test_db
    client = get_client()
    return client[MONGODB_DB_NAME]


def set_test_db(database: Optional[Database]):
    """Set or clear a custom database instance for integration/unit testing."""
    global _test_db
    _test_db = database


def ping_db() -> bool:
    """Ping the database to verify connectivity. Returns True on success, False on failure."""
    try:
        db = get_db()
        db.command("ping")
        return True
    except Exception as e:
        logger.error("MongoDB ping failed: %s", type(e).__name__)
        return False


def init_db(database: Optional[Database] = None):
    """
    Ensure all required indexes exist across users, cases, and case_events.
    Idempotent and safe to run on startup.
    Does NOT automatically seed demo accounts in production.
    """
    db = database if database is not None else get_db()
    logger.info("Initializing MongoDB indexes on database: %s", db.name)

    # 1. Users collection indexes
    users = db.users
    users.create_index("username", unique=True, name="idx_users_username_unique")
    users.create_index("id", unique=True, name="idx_users_id_unique")
    users.create_index("role", name="idx_users_role")
    users.create_index("patient_email", unique=True, sparse=True, name="idx_users_patient_email_unique")
    users.create_index("patient_email_key", unique=True, sparse=True, name="idx_users_patient_email_key_unique")
    db.patients.create_index("id", unique=True)

    # 2. Cases collection indexes
    # Migrate legacy single-walkthrough-per-case unique index to per-(case_id, eye)
    try:
        for idx_name, idx_info in db.walkthroughs.index_information().items():
            if idx_info.get("unique") and list(idx_info.get("key") or []) == [("case_id", 1)]:
                db.walkthroughs.drop_index(idx_name)
    except Exception:
        logger.warning("Could not drop legacy walkthroughs case_id index")
    db.walkthroughs.create_index(
        [("case_id", ASCENDING), ("eye", ASCENDING)],
        unique=True,
        name="idx_walkthroughs_case_eye_unique",
    )
    cases = db.cases
    cases.create_index("id", unique=True, name="idx_cases_id_unique")
    cases.create_index(
        "public_report_access_token",
        unique=True,
        sparse=True,
        name="idx_cases_public_report_access_token_unique",
    )
    cases.create_index(
        [("assigned_doctor_id", ASCENDING), ("status", ASCENDING), ("simulated", ASCENDING)],
        name="idx_cases_doc_status_sim",
    )
    cases.create_index(
        [("health_worker_id", ASCENDING), ("submitted_at", DESCENDING)],
        name="idx_cases_hw_submitted",
    )
    cases.create_index(
        [("assigned_doctor_id", ASCENDING), ("urgent", DESCENDING), ("submitted_at", ASCENDING)],
        name="idx_cases_doc_queue_order",
    )
    cases.create_index("submitted_at", name="idx_cases_submitted_at")
    cases.create_index("simulated", name="idx_cases_simulated")
    cases.create_index("patient_id", name="idx_cases_patient_id")
    db.case_identities.create_index("case_id", name="idx_case_identities_case_id")

    db.care_plans.create_index([("case_id", ASCENDING), ("version", DESCENDING)], unique=True)
    db.care_plan_drafts.create_index("id", unique=True)
    db.care_plan_drafts.create_index("expires_at", expireAfterSeconds=0)
    db.care_plan_drafts.create_index([("case_id", ASCENDING), ("doctor_id", ASCENDING)])
    db.care_templates.create_index([("key", ASCENDING), ("version", ASCENDING)], unique=True,
                                   name="idx_template_key_version")
    db.care_templates.create_index("key", unique=True, name="idx_template_single_active",
                                   partialFilterExpression={"status": "active"})
    db.care_templates.create_index([("scope", ASCENDING), ("grade", ASCENDING), ("profile_tag", ASCENDING),
                                    ("status", ASCENDING)])
    db.patient_profiles.create_index("patient_id", unique=True)
    db.config_audit.create_index([("created_at", DESCENDING), ("target_id", ASCENDING)])
    db.message_catalog.create_index([("language", ASCENDING), ("key", ASCENDING), ("version", DESCENDING)],
                                    unique=True)
    db.patient_tokens.create_index("token_hash", unique=True)
    db.patient_tokens.create_index("expires_at", expireAfterSeconds=0)
    db.patient_entries.create_index([("patient_id", ASCENDING), ("kind", ASCENDING), ("recorded_at", DESCENDING)])
    db.patient_entries.create_index([("patient_id", ASCENDING), ("kind", ASCENDING), ("client_id", ASCENDING)], unique=True)
    db.patient_audit.create_index([("patient_id", ASCENDING), ("created_at", DESCENDING)])
    db.auth_attempts.create_index("created_at", expireAfterSeconds=3600)
    db.request_limits.create_index("expires_at", expireAfterSeconds=0)
    db.patient_invitations.create_index("case_id", unique=True, sparse=True)
    db.patient_privacy_requests.create_index([("patient_id", ASCENDING), ("created_at", DESCENDING)])

    # 3. Case events collection indexes
    case_events = db.case_events
    case_events.create_index(
        [("case_id", ASCENDING), ("created_at", ASCENDING)],
        name="idx_events_case_time",
    )

    # 4. Doctor-to-doctor transfer requests
    transfers = db.transfer_requests
    transfers.create_index("id", unique=True, name="idx_transfer_requests_id_unique")
    transfers.create_index("case_id", name="idx_transfer_requests_case_id")
    transfers.create_index("to_doctor_id", name="idx_transfer_requests_to_doctor")
    transfers.create_index("status", name="idx_transfer_requests_status")
    transfers.create_index(
        [("case_id", ASCENDING), ("status", ASCENDING)],
        name="idx_transfer_requests_case_status",
    )
    transfers.create_index(
        [("to_doctor_id", ASCENDING), ("status", ASCENDING), ("created_at", DESCENDING)],
        name="idx_transfer_requests_inbox",
    )

    # 5. Patient email notification outbox
    notifications = db.notifications
    notifications.create_index("id", unique=True, name="idx_notifications_id_unique")
    notifications.create_index("dedupe_key", unique=True, name="idx_notifications_dedupe_unique")
    notifications.create_index("case_id", name="idx_notifications_case_id")
    notifications.create_index("status", name="idx_notifications_status")

    logger.info("MongoDB index initialization completed.")


def get_next_user_id(db: Optional[Database] = None) -> int:
    """
    Generate the next sequential integer user ID to maintain 100% compatibility
    with existing frontend TypeScript contracts (User.id: number).
    """
    database = db or get_db()
    highest = database.users.find_one(sort=[("id", DESCENDING)], projection={"id": 1})
    if highest and isinstance(highest.get("id"), int):
        return highest["id"] + 1
    return 1


def doc_to_dict(doc: Optional[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    """
    Convert a MongoDB BSON document into a JSON-serializable Python dict.
    Strips internal `_id` and formats datetime fields to ISO strings.
    """
    if doc is None:
        return None
    res = dict(doc)
    res.pop("_id", None)
    res.pop("public_report_access_token", None)
    for k, v in list(res.items()):
        if isinstance(v, (datetime.datetime, datetime.date)):
            res[k] = v.isoformat()
    return res
