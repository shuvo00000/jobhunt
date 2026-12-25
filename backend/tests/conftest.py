from datetime import datetime

import pytest
from fastapi.testclient import TestClient

from backend.app import create_app
from jobhunt_core import register, sources

SETTINGS = ("ADZUNA_APP_ID", "ADZUNA_APP_KEY", "REED_API_KEY", "GREENHOUSE_BOARDS", "LEVER_SITES", "ANTHROPIC_API_KEY",
            "SEARCH_TERMS", "LOCATION", "BOARD_LOCATIONS", "BOARD_TITLES", "NEED_SPONSORSHIP", "FOLLOW_UP_DAYS",
            "TITLE_MUST_NOT_CONTAIN", "BODY_MUST_NOT_CONTAIN", "MAX_YEARS_EXPERIENCE", "MAX_DAYS_OLD", "DISTANCE_MILES")
REGISTER = """Organisation Name,Town/City,County,Type & Rating,Route
ACME LIMITED,London,,Worker (A rating),Skilled Worker
"""


def advert(ident, title="Graduate Developer", company="Acme Ltd", description="Python and SQL.", source="greenhouse:acme", **more):
    more = {"location": "London", "url": f"https://example.test/{ident}", "posted": f"{datetime.now():%Y-%m-%d}", **more}
    return sources.make_job(source, ident, title=title, company=company, description=description, **more)


class Boards:
    """Stands in for the job boards: tests set what they return."""
    jobs: list = []
    problems: list = []
    error = None

    def fetch_all(self, settings):
        self.settings = settings
        if self.error:
            raise self.error
        return [dict(job) for job in self.jobs], list(self.problems)


@pytest.fixture
def boards(monkeypatch):
    for name in SETTINGS:
        monkeypatch.setenv(name, "")
    monkeypatch.setenv("AI_PROVIDER", "off")  # tests must not find a model that happens to be running
    fake = Boards()
    monkeypatch.setattr(sources, "fetch_all", fake.fetch_all)
    monkeypatch.setattr(register, "refresh", lambda path, force=False: "")
    return fake


@pytest.fixture
def folder(tmp_path):
    (tmp_path / "register.csv").write_text(REGISTER, encoding="utf-8")
    return tmp_path


@pytest.fixture
def client(boards, folder):
    app = create_app(folder / "jobs.db", folder / "register.csv", folder / "no-frontend", background=False)
    with TestClient(app, base_url="http://127.0.0.1") as client:
        yield client


@pytest.fixture
def discover(client, boards):
    """Run a search that returns these adverts, and give back the finished run."""
    def run(*jobs, problems=(), **changes):
        boards.jobs, boards.problems = list(jobs), list(problems)
        search = client.get("/api/searches").json()[0]
        body = {**search, "greenhouse_boards": ["acme"], **changes}
        assert client.put(f"/api/searches/{search['id']}", json=body).status_code == 200
        started = client.post("/api/jobs/search", json={"search_id": search["id"]})
        assert started.status_code == 202, started.text
        return client.get(f"/api/discovery/runs/{started.json()['id']}").json()
    return run
