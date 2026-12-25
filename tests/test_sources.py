import contextlib
import io
import os
import tempfile
import threading
import unittest
from datetime import datetime
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from unittest import mock

from jobhunt_core import net, register, sources
from jobhunt_core.config import Settings, load_env

TODAY = datetime.now()


class SourceTests(unittest.TestCase):
    def fetch(self, function, reply, target="x", **settings):
        with mock.patch.object(sources, "request_json", return_value=reply):
            return function(target, Settings(**settings))

    def test_reed_dates_and_age_limit(self):
        rows = [{"jobId": 1, "jobTitle": "New", "date": f"{TODAY:%d/%m/%Y}", "minimumSalary": 32000, "maximumSalary": 38000},
                {"jobId": 2, "jobTitle": "Old", "date": "01/02/2020"}]
        jobs = self.fetch(sources.fetch_reed, {"results": rows})
        self.assertEqual([job["title"] for job in jobs], ["New"])
        self.assertEqual(jobs[0]["posted"], f"{TODAY:%Y-%m-%d}")
        self.assertEqual(jobs[0]["salary"], "£32,000 to £38,000")
        self.assertFalse(jobs[0]["full_text"])

    def test_adzuna_copes_with_missing_fields_and_ignores_guessed_salaries(self):
        rows = [{"id": 1, "title": "<strong>Graduate</strong> Dev", "company": None, "location": None,
                 "salary_min": 30000, "salary_is_predicted": "1"}]
        job = self.fetch(sources.fetch_adzuna, {"results": rows})[0]
        self.assertEqual((job["title"], job["company"], job["salary"]), ("Graduate Dev", "", ""))

    def test_greenhouse_keeps_relevant_uk_jobs_only(self):
        def row(ident, title, place):
            return {"id": ident, "title": title, "location": {"name": place}, "company_name": "Monzo",
                    "first_published": "2026-12-01T00:00:00Z", "updated_at": "2026-12-20T00:00:00Z"}
        jobs = self.fetch(sources.fetch_greenhouse, {"jobs": [
            row(1, "Android Engineer", "Barcelona"), row(2, "Backend Engineer", "London"),
            row(3, "Lawyer", "London"), row(4, "Data Analyst", "Remote, UK"),
            row(5, "Data Analyst", "Kyiv, Ukraine")]}, "monzo")
        self.assertEqual([job["uid"] for job in jobs], ["greenhouse:monzo:2", "greenhouse:monzo:4"])
        self.assertEqual((jobs[0]["posted"], jobs[0]["source"]), ("2026-12-01", "greenhouse"))

    def test_lever_reads_the_lists_and_the_closing_section(self):
        row = {"id": "a", "text": "Software Engineer", "categories": {"location": "London"}, "createdAt": 1766577600000,
               "description": "<div>Hello</div>", "lists": [{"text": "You need", "content": "<li>Python</li>"}],
               "additional": "<div>We cannot sponsor visas.</div>"}
        job = self.fetch(sources.fetch_lever, [row])[0]
        self.assertEqual(job["description"], "Hello\nYou need\nPython\nWe cannot sponsor visas.")

    def test_one_broken_source_does_not_stop_the_rest(self):
        keys = {"REED_API_KEY": "k", "ADZUNA_APP_ID": "", "ADZUNA_APP_KEY": ""}
        settings = Settings(terms=["a"], lever_sites=["b"])
        with mock.patch.dict(os.environ, keys), contextlib.redirect_stdout(io.StringIO()), \
                mock.patch.object(sources, "fetch_reed", side_effect=net.RequestFailed("HTTP 500")), \
                mock.patch.object(sources, "fetch_lever", return_value=[{"uid": "1"}]):
            jobs, problems = sources.fetch_all(settings)
            self.assertEqual((len(jobs), len(problems)), (1, 1))
            with self.assertRaises(RuntimeError):
                sources.fetch_all(Settings(terms=["a"]))

    def test_no_sources_is_an_error_not_an_empty_digest(self):
        with mock.patch.dict(os.environ, {"REED_API_KEY": "", "ADZUNA_APP_ID": "", "ADZUNA_APP_KEY": ""}):
            with self.assertRaises(ValueError):
                sources.fetch_all(Settings())


class RegisterTests(unittest.TestCase):
    def setUp(self):
        self.register = register.Register([
            "MONZO BANK LTD.", " Everest Kitchen Ltd T/A Gurkha Swindon", "F-Secure (UK) Limited",
            "Hays Recruitment Ltd", "Marks & Spencer PLC"])

    def test_names_match_despite_spelling_differences(self):
        for name in ("Monzo Bank", "Gurkha Swindon", "Everest Kitchen Limited", "f-secure", "Marks and Spencer"):
            self.assertEqual(self.register.check(name)[0], register.LICENSED, name)

    def test_a_partial_match_is_only_a_maybe(self):
        self.assertEqual(self.register.check("Monzo"), (register.SIMILAR, "MONZO BANK LTD."))
        self.assertEqual(self.register.check("Mon")[0], register.NOT_FOUND)

    def test_recruiters_are_flagged(self):
        self.assertEqual(self.register.check("Hays Recruitment")[0], register.AGENCY)

    def test_only_skilled_worker_licences_count(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "register.csv"
            path.write_text("Organisation Name,Town/City,County,Type & Rating,Route\n"
                            "Alpha Ltd,London,,Worker (A rating),Skilled Worker\n"
                            "Beta Ltd,London,,Temporary Worker (A rating),Creative Worker\n", encoding="utf-8")
            loaded = register.Register.load(path)
        self.assertEqual(loaded.check("Alpha")[0], register.LICENSED)
        self.assertEqual(loaded.check("Beta")[0], register.NOT_FOUND)


class NetTests(unittest.TestCase):
    """Uses a real local web server, because retry code is easy to get wrong with mocks."""

    def setUp(self):
        replies = self.replies = []

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                code, body = replies.pop(0)
                self.send_response(code)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *args):
                pass

        self.server = HTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.url = f"http://127.0.0.1:{self.server.server_port}/?app_key=secret"
        for patch in (mock.patch.object(net.time, "sleep"), mock.patch.dict(os.environ, {"no_proxy": "127.0.0.1"})):
            patch.start()
            self.addCleanup(patch.stop)

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()

    def test_temporary_errors_are_retried(self):
        self.replies += [(503, b""), (429, b""), (200, b'{"ok": 1}')]
        self.assertEqual(net.request_json(self.url), {"ok": 1})

    def test_a_wrong_key_is_not_retried_and_never_printed(self):
        self.replies += [(401, b'{"error": {"message": "bad key"}}')]
        with self.assertRaises(net.RequestFailed) as caught:
            net.request_json(self.url)
        self.assertEqual((str(caught.exception), caught.exception.status), ("HTTP 401 bad key", 401))
        self.assertNotIn("secret", str(caught.exception))


class EnvTests(unittest.TestCase):
    def test_file_saved_by_windows_notepad(self):
        with tempfile.TemporaryDirectory() as folder, mock.patch.dict(os.environ, {"TWO": "real"}, clear=False):
            path = Path(folder) / ".env"
            path.write_text("ONE_TEST_KEY='a=b'\n# note\nTWO=file\n", encoding="utf-8-sig")
            load_env(path)
            self.assertEqual((os.environ["ONE_TEST_KEY"], os.environ["TWO"]), ("a=b", "real"))


if __name__ == "__main__":
    unittest.main()
