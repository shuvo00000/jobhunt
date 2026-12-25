import contextlib
import sqlite3

from alembic.autogenerate import compare_metadata
from alembic.runtime.migration import MigrationContext
from fastapi.testclient import TestClient

from backend.app import create_app
from backend.db import Database
from backend.models import Base
from backend.tests.conftest import advert
from jobhunt_core import storage
from tests.test_app import VERSION_1_TABLE


def rows(path, sql):
    with contextlib.closing(sqlite3.connect(path)) as conn:
        return conn.execute(sql).fetchall()


def test_migrations_produce_exactly_what_the_models_describe(folder):
    database = Database(folder / "jobs.db")
    database.migrate()
    with database.engine.connect() as connection:
        assert compare_metadata(MigrationContext.configure(connection), Base.metadata) == []
    database.close()


def test_a_command_line_database_keeps_its_data_and_is_backed_up_once(boards, folder):
    path = folder / "jobs.db"
    with contextlib.closing(storage.connect(path)) as conn:
        storage.save(conn, {**advert(1, salary="£30,000 to £35,000"), "sponsorship": "offers", "sponsorship_note": "We sponsor."})
        storage.set_status(conn, "acme:1", "applied")
        storage.add_note(conn, "acme:1", "Spoke to Sam")
    before = rows(path, "SELECT uid, title, status, notes, first_seen FROM jobs"), rows(path, "SELECT * FROM history")

    for _ in range(2):  # the second start must not migrate or back up again
        with TestClient(create_app(path, folder / "register.csv"), base_url="http://127.0.0.1") as client:
            application = client.get("/api/applications/greenhouse:acme:1").json()
    assert (rows(path, "SELECT uid, title, status, notes, first_seen FROM jobs"), rows(path, "SELECT * FROM history")) == before
    assert application["stage"] == "applied" and "Spoke to Sam" in application["notes"]
    backups = list((folder / "data" / "backups").glob("*.db"))  # next to these is the first daily backup
    assert len(backups) == 1 and rows(backups[0], "SELECT COUNT(*) FROM jobs") == [(1,)]


def test_a_version_1_database_is_upgraded(boards, folder):
    path = folder / "jobs.db"
    with contextlib.closing(sqlite3.connect(path)) as conn:
        conn.execute(VERSION_1_TABLE)
        conn.execute("INSERT INTO jobs VALUES ('reed:1','reed','Graduate Dev','Acme','London','u','','d',7,'ok','p',"
                     "'applied','2026-09-24T09:00:00','2026-09-25T09:00:00')")
        conn.commit()
    with TestClient(create_app(path, folder / "register.csv"), base_url="http://127.0.0.1") as client:
        board = client.get("/api/applications").json()
        assert [item["uid"] for item in board] == ["reed:1"]
        assert board[0]["url"] == ""  # 'u' is not a web address


def test_the_command_line_can_still_use_an_upgraded_database(client, folder, discover):
    discover(advert(1))
    with contextlib.closing(storage.connect(folder / "jobs.db")) as conn:
        storage.set_status(conn, "acme:1", "interview")
        storage.save(conn, {**advert(2, "Junior Engineer"), "status": "new"})
        assert storage.report(conn)["counts"] == {"interview": 1, "new": 1}
    assert client.get("/api/applications").json()[0]["stage"] == "interview"
