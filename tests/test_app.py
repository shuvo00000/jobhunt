"""Runs the real command line against fake job boards and a temporary folder."""

import contextlib
import io
import json
import os
import sqlite3
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest import mock

import jobhunt
from jobhunt_core import ai, digest, register, sources, storage
from jobhunt_core.config import Settings
from jobhunt_core.net import RequestFailed

VERSION_1_TABLE = """CREATE TABLE jobs (
    uid TEXT PRIMARY KEY, source TEXT NOT NULL, title TEXT NOT NULL, company TEXT, location TEXT, url TEXT,
    posted TEXT, description TEXT, score INTEGER, verdict TEXT, pitch TEXT, status TEXT NOT NULL DEFAULT 'new',
    first_seen TEXT NOT NULL, updated_at TEXT NOT NULL)"""


def advert(source, ident, title="Graduate Developer", company="Acme Ltd", description="Python.", **more):
    return sources.make_job(source, ident, title=title, company=company, description=description,
                            url=f"https://example.test/{ident}", **more)


class AppCase(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        self.adverts, self.problems = [], []
        environment = {name: "" for name in ("ANTHROPIC_API_KEY", "SMTP_HOST", "NEED_SPONSORSHIP", "ANTHROPIC_MODEL")}
        for patch in (
            mock.patch.object(jobhunt, "ROOT", self.folder),
            mock.patch.object(jobhunt, "DB_PATH", self.folder / "jobs.db"),
            mock.patch.object(jobhunt, "DIGEST_DIR", self.folder / "digests"),
            mock.patch.object(jobhunt, "LETTER_DIR", self.folder / "letters"),
            mock.patch.object(jobhunt, "PROFILE_PATH", self.folder / "profile.md"),
            mock.patch.object(jobhunt, "REGISTER_PATH", self.folder / "register.csv"),
            mock.patch.object(jobhunt.time, "sleep"),
            mock.patch.object(register, "refresh", return_value=""),
            mock.patch.object(sources, "fetch_all", side_effect=lambda settings: (
                [dict(job) for job in self.adverts], list(self.problems))),
            mock.patch.dict(os.environ, environment),
        ):
            patch.start()
            self.addCleanup(patch.stop)
        (self.folder / "register.csv").write_text(
            "Organisation Name,Town/City,County,Type & Rating,Route\nACME LIMITED,London,,Worker (A rating),Skilled Worker\n")

    def run_app(self, *arguments, expect=0):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = jobhunt.main(list(arguments))
        self.assertEqual(code, expect, err.getvalue())
        return out.getvalue() + err.getvalue()

    def digest(self):
        return (self.folder / "digests" / f"{datetime.now():%Y-%m-%d}.md").read_text(encoding="utf-8")


class SearchAndTrackTests(AppCase):
    def test_second_run_on_the_same_day_keeps_the_first_jobs(self):
        self.adverts = [advert("adzuna", 1, "First job")]
        self.run_app()
        self.adverts.append(advert("adzuna", 2, "Second job"))
        self.run_app()
        self.run_app()
        self.assertIn("First job", self.digest())
        self.assertIn("Second job", self.digest())

    def test_digest_shows_uid_licence_and_what_was_hidden(self):
        self.adverts = [advert("lever:x", 1), advert("lever:x", 2, "Senior Developer")]
        self.run_app()
        text = self.digest()
        self.assertIn("UID: `lever:x:1`", text)
        self.assertIn("listed as ACME LIMITED", text)
        self.assertIn("title contains 'senior'", text)

    def test_reed_refusal_hidden_in_the_full_advert_is_found(self):
        self.adverts = [advert("reed", 5, full_text=False)]
        full = {"jobDescription": "<p>Python.</p><p>We cannot sponsor visas.</p>"}
        with mock.patch.object(sources, "request_json", return_value=full):
            self.run_app()
        self.assertIn("We cannot sponsor visas", self.run_app("--list", "filtered"))

    def test_reed_details_failure_keeps_the_job_and_says_so(self):
        self.adverts = [advert("reed", 5, full_text=False)]
        with mock.patch.object(sources, "request_json", side_effect=RequestFailed("HTTP 500")):
            self.assertIn("warning", self.run_app())
        self.assertIn("only gives the start", self.digest())
        self.assertIn("may be incomplete", self.digest())

    def test_same_role_on_two_boards_appears_once_but_agency_posts_all_stay(self):
        self.adverts = [advert("adzuna", 1, full_text=False), advert("lever:x", 2, company="ACME"),
                        advert("adzuna", 3, "Engineer", "Agency"), advert("adzuna", 4, "Engineer", "Agency")]
        self.assertIn("3 new, 1 repeated", self.run_app())
        self.assertNotIn("adzuna:1`", self.digest())  # the copy with the full advert is kept

    def test_demo_does_not_touch_real_data(self):
        with mock.patch.object(jobhunt, "ROOT", Path(__file__).resolve().parents[1]):
            self.run_app("--demo")
        self.assertFalse((self.folder / "jobs.db").exists())
        self.assertEqual([path.name for path in (self.folder / "digests").iterdir()], ["demo.md"])

    def test_tracking(self):
        self.adverts = [advert("adzuna", 77)]
        self.run_app()
        self.run_app("--applied", "77")
        self.run_app("--note", "77", "Spoke to Sam")
        self.run_app("--set-status", "77", "interview")
        self.run_app("--set-status", "77", "rejected")
        shown = self.run_app("--show", "77")
        self.assertIn("Spoke to Sam", shown)
        self.assertIn("interview", shown)
        self.assertIn("1 applications, 1 reached interview (100%)", self.run_app("--report"))
        self.run_app("--set-status", "77", "nonsense", expect=2)
        self.run_app("--show", "missing", expect=2)

    def test_follow_up_after_silence(self):
        self.adverts = [advert("adzuna", 9)]
        self.run_app()
        self.run_app("--applied", "9")
        self.assertNotIn("No reply after", self.run_app("--report"))
        conn = sqlite3.connect(self.folder / "jobs.db")
        conn.execute("UPDATE history SET at = '2026-01-01T09:00:00'")
        conn.commit()
        conn.close()
        self.assertIn("No reply after 14 days", self.run_app("--report"))

    def test_a_version_1_database_is_upgraded_without_losing_anything(self):
        conn = sqlite3.connect(self.folder / "jobs.db")
        conn.execute(VERSION_1_TABLE)
        conn.execute("INSERT INTO jobs VALUES ('reed:1','reed','Graduate Dev','Acme','London','u','01/09/2026','d',7,'ok','p',"
                     "'applied','2026-09-24T09:00:00','2026-09-25T09:00:00')")
        conn.commit()
        conn.close()
        for _ in range(2):  # the second run must not upgrade twice
            report = self.run_app("--report")
        self.assertIn("1 applications", report)
        self.assertIn("No reply after", report)
        self.assertIn("Graduate Dev", self.run_app("--show", "reed:1"))

    def test_email_settings_are_checked_before_searching(self):
        self.assertIn("SMTP_HOST", self.run_app("--email", expect=2))
        self.assertFalse((self.folder / "digests").exists())


class ScoringTests(AppCase):
    """Scoring runs through the same app, with the API reply faked."""

    def setUp(self):
        super().setUp()
        os.environ["ANTHROPIC_API_KEY"] = "test"
        (self.folder / "profile.md").write_text("Python graduate", encoding="utf-8")
        self.requests = []
        self.reply = {"stop_reason": "end_turn", "content": [
            {"type": "thinking", "thinking": "hmm"},
            {"type": "text", "text": json.dumps({"score": 8, "verdict": "Good \u2014 fit", "pitch": "Hello"})}]}
        patch = mock.patch.object(ai, "request_json", side_effect=self.answer)
        patch.start()
        self.addCleanup(patch.stop)

    def answer(self, url, headers, payload, timeout):
        self.requests.append(payload)
        if isinstance(self.reply, Exception):
            raise self.reply
        return self.reply

    def test_score_is_saved_and_shown(self):
        self.adverts = [advert("adzuna", 1)]
        self.run_app()
        self.assertIn("(8/10)", self.digest())
        self.assertIn("Good, fit", self.digest())

    def test_jobs_over_the_limit_are_scored_next_time(self):
        self.adverts = [advert("adzuna", number, f"Job {number}") for number in range(3)]
        self.assertIn("2 scored", self.run_app("--limit", "2"))
        self.assertIn("1 scored", self.run_app("--limit", "2"))

    def test_a_wrong_key_stops_after_one_try(self):
        self.adverts = [advert("adzuna", number, f"Job {number}") for number in range(3)]
        self.reply = RequestFailed("HTTP 401 invalid x-api-key", 401)
        self.assertIn("invalid x-api-key", self.run_app())
        self.assertEqual(len(self.requests), 1)
        self.assertIn("Scoring stopped", self.digest())

    def test_unusable_replies_leave_the_job_unscored(self):
        self.adverts = [advert("adzuna", 1)]
        for reply in ({"stop_reason": "max_tokens", "content": []},
                      {"stop_reason": "end_turn", "content": [{"type": "text", "text": '{"score": 11}'}]},
                      {"stop_reason": "end_turn", "content": [{"type": "text", "text": "sorry"}]}):
            self.reply = reply
            self.assertIn("0 scored", self.run_app())

    def test_no_profile_means_no_scoring(self):
        (self.folder / "profile.md").unlink()
        self.adverts = [advert("adzuna", 1)]
        self.assertIn("copy profile.example.md", self.run_app())
        self.assertEqual(self.requests, [])

    def test_letters_never_overwrite_an_earlier_draft(self):
        self.adverts = [advert("adzuna", 1)]
        self.run_app()
        self.run_app("--draft", "adzuna:1")
        self.run_app("--draft", "adzuna:1")
        self.assertEqual(len(list((self.folder / "letters").iterdir())), 2)


class DigestTests(unittest.TestCase):
    def test_every_job_lands_in_exactly_one_group(self):
        conn = storage.connect(":memory:")
        texts = ["We sponsor visas.", "Python.", "You need unrestricted right to work in the UK."]
        for number, text in enumerate(texts):
            job = advert("lever:x", number, f"Job {number}", description=text)
            jobhunt.sort_jobs(conn, [job], Settings(), None, [], live=False)
        with tempfile.TemporaryDirectory() as folder:
            path = digest.write(Path(folder) / "d.md", storage.seen_on(conn, f"{datetime.now():%Y-%m-%d}"), [], [], True)
            text = path.read_text(encoding="utf-8")
        conn.close()
        for number in range(3):
            self.assertEqual(text.count(f"### Job {number} "), 1)
        self.assertIn("Doubtful, read the wording first (1)", text)


if __name__ == "__main__":
    unittest.main()
