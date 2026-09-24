import importlib.util
import tempfile
import unittest
from pathlib import Path


MODULE_PATH = Path(__file__).resolve().parents[1] / "jobhunt.py"
SPEC = importlib.util.spec_from_file_location("jobhunt", MODULE_PATH)
jobhunt = importlib.util.module_from_spec(SPEC)
assert SPEC.loader is not None
SPEC.loader.exec_module(jobhunt)


class FilteringTests(unittest.TestCase):
    def setUp(self):
        self.settings = jobhunt.config()

    def test_senior_job_is_filtered(self):
        accepted, reason = jobhunt.passes_rules({"title": "Senior Python Engineer", "description": "Good role"}, self.settings)
        self.assertFalse(accepted)
        self.assertIn("senior", reason)

    def test_clearance_job_is_filtered(self):
        accepted, reason = jobhunt.passes_rules({"title": "Graduate Engineer", "description": "SC cleared candidates only"}, self.settings)
        self.assertFalse(accepted)
        self.assertIn("sc cleared", reason)

    def test_relevant_job_is_kept(self):
        accepted, reason = jobhunt.passes_rules({"title": "Graduate Python Engineer", "description": "Training and mentoring provided"}, self.settings)
        self.assertTrue(accepted)
        self.assertEqual(reason, "")


class StorageTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.original_db = jobhunt.DB_PATH
        jobhunt.DB_PATH = Path(self.temp_dir.name) / "jobs.db"
        self.conn = jobhunt.init_db()
        self.job = {
            "uid": "test:1", "source": "test", "title": "Graduate Engineer", "company": "Example",
            "location": "London", "url": "https://example.test/1", "posted": "2026-01-01",
            "description": "A role", "status": "new",
        }

    def tearDown(self):
        self.conn.close()
        jobhunt.DB_PATH = self.original_db
        self.temp_dir.cleanup()

    def test_saved_job_is_no_longer_unseen(self):
        self.assertEqual(jobhunt.unseen_jobs(self.conn, [self.job]), [self.job])
        jobhunt.save_job(self.conn, self.job)
        self.assertEqual(jobhunt.unseen_jobs(self.conn, [self.job]), [])

    def test_status_can_change(self):
        jobhunt.save_job(self.conn, self.job)
        jobhunt.set_status(self.conn, "test:1", "applied")
        row = self.conn.execute("SELECT status FROM jobs WHERE uid = 'test:1'").fetchone()
        self.assertEqual(row["status"], "applied")


if __name__ == "__main__":
    unittest.main()
