import tempfile
import unittest
from pathlib import Path
import core

class CoreTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        core.DB_PATH = Path(self.tmp.name) / "test.db"
        core.TOKEN_PATH = Path(self.tmp.name) / "token.json"
        core.init_db()

    def tearDown(self):
        self.tmp.cleanup()

    def test_add_and_list_creator(self):
        core.add_creator("Demo Creator", "YouTube", "https://example.com", "hello@example.com", "tech", "")
        rows = core.list_creators()
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["name"], "Demo Creator")
        self.assertEqual(rows[0]["status"], "New")

    def test_reject_invalid_email(self):
        with self.assertRaises(ValueError):
            core.add_creator("Demo", email="not-an-email")

    def test_campaign_and_draft_log(self):
        creator_id = core.add_creator("Demo", email="demo@example.com")
        campaign_id = core.add_campaign("Launch")
        core.log_draft(creator_id, campaign_id, "demo@example.com", "Hello", "draft123")
        self.assertEqual(len(core.list_campaigns()), 1)
        self.assertEqual(core.list_drafts()[0]["gmail_draft_id"], "draft123")

    def test_fallback_email(self):
        creator = {"name": "Asha", "platform": "YouTube", "niche": "tech", "profile_url": "", "notes": ""}
        result = core._fallback_email(creator, "Example startup", "Let's collaborate")
        self.assertTrue(result["subject"])
        self.assertIn("Asha", result["body"])
        self.assertIn("won't follow up", result["body"].lower())

if __name__ == "__main__":
    unittest.main()
