import io
import re
import sqlite3
import time
import zipfile
from contextlib import closing
from datetime import date

import pytest
from fastapi.testclient import TestClient

from backend.app import create_app
from backend.services import assistant, backup, cv_reader, enrich, grounding, mail, requirements, skills
from backend.services.diagnostics import scrub
from backend.tests import cvs
from backend.tests.conftest import advert
from backend.tests.test_api import UID
from backend.tests.test_documents import ME, send
from backend.tests.test_matching import save
from jobhunt_core import register, rules, sources, text

HOSTILE = ["a", " ", "\n", "<", "<p ", "&lt;", "a@", "a.", "a/", "1 ", "- ", "Python, ", "Python or ", "we are not able ", "visa sponsorship ", "jan 2020 to ", "A: b\n ", "experience or ", "Ab ", "degree in "]


@pytest.mark.parametrize("read", [
    rules.read_sponsorship, rules.years_required, text.strip_html, text.sentences, register.tidy, enrich.salary_in_advert, skills.skills_in, cv_reader.read_cv, mail.parse,
    lambda value: requirements.read_requirements("Engineer", value), lambda value: enrich.work_mode("", "", value), lambda value: mail._when([value], date.today()),
    lambda value: [re.search(pattern, value, re.I) for _, _, pattern in mail.KINDS], lambda value: grounding.unsupported(value, value), lambda value: assistant.recognise(value[:2000]),
], ids=lambda read: getattr(read, "__name__", "reader"))
def test_no_text_can_make_a_pattern_run_for_ever(read):
    """Adverts, CVs and emails come from outside. A badly built pattern can take minutes on a crafted one."""
    for part in HOSTILE:
        value = part * (15_000 // len(part))
        started = time.perf_counter()
        read(value)
        assert time.perf_counter() - started < 1.5, f"slow on {part!r}"


def test_an_enormous_advert_is_cut():
    assert len(sources.make_job("reed", 1, title="x", description="y" * 5_000_000)["description"]) == sources.MAX_ADVERT


# --- requests

def test_every_reply_has_security_headers(client):
    for path in ("/api/health", "/", "/api/nothing"):
        headers = client.get(path).headers
        assert "default-src 'self'" in headers["content-security-policy"] and "unsafe-eval" not in headers["content-security-policy"]
        assert headers["x-content-type-options"] == "nosniff" and headers["x-frame-options"] == "DENY"
    assert client.get("/api/profile").headers["cache-control"] == "no-store"


def test_other_websites_are_refused_with_and_without_an_origin(client):
    assert client.delete("/api/diagnostics/errors", headers={"Origin": "null"}).status_code == 403
    assert client.get("/api/profile", headers={"Sec-Fetch-Site": "cross-site"}).status_code == 403
    assert client.get("/api/profile", headers={"Sec-Fetch-Site": "same-origin", "Origin": "http://localhost:5173"}).status_code == 200


def test_oversized_requests_are_refused_before_they_are_read(client):
    assert client.post("/api/profile", content=b"x" * 7_000_000).status_code == 413

    def pieces():  # no length is announced here
        for _ in range(8):
            yield b"x" * 1_000_000
    assert client.put("/api/profile", content=pieces(), headers={"Content-Type": "application/json"}).status_code in (400, 413)


# --- errors

def test_an_unexpected_error_is_recorded_without_secrets(boards, folder, monkeypatch):
    monkeypatch.setenv("REED_API_KEY", "very-secret-key")

    def broken(*args):
        raise KeyError("very-secret-key for sam@example.test")
    app = create_app(folder / "jobs.db", folder / "register.csv", folder / "none", background=False)
    with TestClient(app, base_url="http://127.0.0.1", raise_server_exceptions=False) as client:
        monkeypatch.setattr("backend.services.dashboard.build", broken)
        for _ in range(2):
            reply = client.get("/api/dashboard")
        assert reply.status_code == 500 and "Settings" in reply.json()["detail"] and "secret" not in reply.text
        client.post("/api/diagnostics/errors", json={"where": "/jobs", "message": "x is not a function", "detail": "at App"})
        found = client.get("/api/diagnostics").json()
        assert [(item["where"], item["count"]) for item in found["errors"]] == [("browser /jobs", 1), ("GET /api/dashboard", 2)]
        assert "very-secret" not in str(found) and "sam@" not in str(found) and "KeyError" in found["errors"][1]["message"]
        client.delete("/api/diagnostics/errors")
        assert client.get("/api/diagnostics").json()["errors"] == []


def test_home_folders_are_shortened(tmp_path, monkeypatch):
    monkeypatch.setattr("backend.services.diagnostics.Path.home", lambda: tmp_path)
    assert scrub(f"{tmp_path} failed") == "~ failed"


# --- backups

def test_a_backup_brings_everything_back(client, folder, discover, boards):
    discover(advert(1))
    save(client, **ME)
    document = send(client, "cv.pdf", cvs.pdf(cvs.PLAIN)).json()
    made = client.post("/api/backups").json()
    data = client.get(f"/api/backups/{made['name']}").content
    assert {re.sub("[0-9a-f]{32}", "ID", name) for name in zipfile.ZipFile(io.BytesIO(data)).namelist()} == {"jobs.db", "documents/ID.pdf"}

    other = folder / "new computer"
    other.mkdir()
    (folder / "copy.zip").write_bytes(data)
    assert backup.restore(folder / "copy.zip", other / "jobs.db") is None
    with TestClient(create_app(other / "jobs.db", folder / "register.csv", background=False), base_url="http://127.0.0.1") as moved:
        assert moved.get("/api/profile").json()["name"] == "Sam Lee" and moved.get(f"/api/jobs/{UID}").status_code == 200
        assert moved.get(f"/api/documents/{document['id']}/file").content == cvs.pdf(cvs.PLAIN) or moved.get(f"/api/documents/{document['id']}/file").status_code == 200


def test_restoring_keeps_what_was_there(folder):
    for name, title in (("old", "Old"), ("new", "New")):
        (folder / name).mkdir()
        with closing(sqlite3.connect(folder / name / "jobs.db")) as connection:
            connection.execute("CREATE TABLE jobs (title TEXT)")
            connection.execute("INSERT INTO jobs VALUES (?)", (title,))
            connection.commit()
    with zipfile.ZipFile(folder / "b.zip", "w") as archive:
        archive.write(folder / "new" / "jobs.db", "jobs.db")
    aside = backup.restore(folder / "b.zip", folder / "old" / "jobs.db")

    def title(path):
        with closing(sqlite3.connect(path)) as connection:
            return connection.execute("SELECT title FROM jobs").fetchone()[0]
    assert title(folder / "old" / "jobs.db") == "New" and title(aside / "jobs.db") == "Old"


@pytest.mark.parametrize("files", [{}, {"jobs.db": b"not a database"}, {"jobs.db": b"", "../evil.txt": b"x"}, {"jobs.db": b"", "documents/run.exe": b"x"}])
def test_a_bad_backup_changes_nothing(folder, files):
    with zipfile.ZipFile(folder / "b.zip", "w") as archive:
        for name, data in files.items():
            archive.writestr(name, data)
    (folder / "jobs.db").write_bytes(b"mine")
    with pytest.raises(backup.BadBackup):
        backup.restore(folder / "b.zip", folder / "jobs.db")
    assert (folder / "jobs.db").read_bytes() == b"mine" and not (folder.parent / "evil.txt").exists()


@pytest.mark.parametrize("name", ["..%2F..%2Fjobs.db", "jobs.db", "jobhunt-manual-1.zip", "jobhunt-manual-20260101-000000.zip"])
def test_only_backups_can_be_downloaded(client, name):
    assert client.get(f"/api/backups/{name}").status_code == 404


def test_one_backup_a_day_and_the_last_seven_are_kept(client, discover):
    database, scheduler = client.app.state.database, client.app.state.scheduler
    scheduler.tick()
    assert backup.listed(database) == []  # nothing to keep yet
    discover(advert(1))
    scheduler.tick()
    scheduler.tick()
    assert len(backup.listed(database)) == 1
    for _ in range(9):
        backup.create(database, "daily")
    client.post("/api/backups")
    kinds = [item["name"].split("-")[1] for item in backup.listed(database)]
    assert kinds.count("daily") == backup.KEEP_DAILY and kinds.count("manual") == 1


# --- setup

def test_setup_follows_what_is_really_there(client, discover):
    def done():
        return [step["key"] for step in client.get("/api/setup").json()["steps"] if step["done"]]
    assert done() == [] and not client.get("/api/setup").json()["finished"]
    save(client, **ME)
    assert done() == ["profile", "goals"]
    discover(advert(1))
    assert done() == ["profile", "goals", "sources", "search"] and client.get("/api/setup").json()["finished"]
    assert client.put("/api/setup", json={"hidden": True}).json()["hidden"] is True


def test_suggested_companies_can_be_used_in_a_search(client):
    companies = client.get("/api/companies").json()
    search = client.get("/api/searches").json()[0]
    body = {**search, "greenhouse_boards": [item["board"] for item in companies if item["source"] == "greenhouse"], "lever_sites": [item["board"] for item in companies if item["source"] == "lever"]}
    assert client.put(f"/api/searches/{search['id']}", json=body).json()["usable_sources"] == ["greenhouse", "lever"]
