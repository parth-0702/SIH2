"""Configuration storage and seed safety contracts."""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / ".test_deps"))
sys.path.insert(0, str(ROOT / "services" / "backend"))

import mongomock
from pymongo.errors import DuplicateKeyError
from config_schema import validate_config
from db import init_db
from seed_templates import seed


class ConfigPhase1Test(unittest.TestCase):
    def test_schema_rejects_unknown_keys_and_range(self):
        self.assertIn("features", validate_config({"schema_version": 1, "features": {"invented": True}}))
        self.assertIn("monitoring.glucose_frequency.per_day", validate_config({
            "schema_version": 1, "monitoring": {"glucose_frequency": {"per_day": 13}}}))
        self.assertEqual(validate_config({"schema_version": 1}), {})

    def test_seed_is_explicit_draft_and_index_is_unique(self):
        db = mongomock.MongoClient().config_phase1
        init_db(db)
        self.assertEqual(db.care_templates.count_documents({}), 0)
        self.assertEqual(seed(db, 7), 6)
        self.assertEqual(seed(db, 7), 0)
        self.assertEqual(db.care_templates.count_documents({"clinically_validated": False,
                                                            "status": "draft", "source": ""}), 6)
        first = db.care_templates.find_one({"key": "global_default"})
        db.care_templates.insert_one({**{k: v for k, v in first.items() if k != "_id"},
                                      "id": "second", "version": 2, "status": "active"})
        with self.assertRaises(DuplicateKeyError):
            db.care_templates.insert_one({**{k: v for k, v in first.items() if k != "_id"},
                                          "id": "third", "version": 3, "status": "active"})


if __name__ == "__main__":
    unittest.main()
