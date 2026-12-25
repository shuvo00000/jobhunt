from datetime import date, timedelta

import pytest

from backend.tests.conftest import advert
from jobhunt_core import register, sources
from jobhunt_core.net import RequestFailed

UID = "greenhouse:acme:1"


def day(offset=0):
    return (date.today() + timedelta(days=offset)).isoformat()


def titles(client, **params):
    response = client.get("/api/jobs", params=params)
    assert response.status_code == 200, response.text
    return [job["title"] for job in response.json()["items"]]


# --- discovery

def test_an_empty_database_reports_zeroes_and_no_made_up_data(client):
    data = client.get("/api/dashboard").json()
    assert set(data["metrics"].values()) == {0}
    assert data["summary"] == "" and data["recent"] == [] and data["recommended"] == []


def test_a_search_without_a_usable_source_is_refused_with_an_explanation(client):
    response = client.post("/api/jobs/search", json={"search_id": 1})
    assert response.status_code == 400 and "company board" in response.json()["detail"]


def test_discovery_stores_new_jobs_and_hides_clear_mismatches(client, discover):
    run = discover(advert(1), advert(2, "Senior Developer"), advert(3, "Developer", description="We cannot sponsor visas."))
    assert (run["status"], run["found"], run["added"], run["hidden"]) == ("succeeded", 3, 1, 2)
    assert titles(client) == ["Graduate Developer"]
    hidden = {job["title"]: job["hidden_reason"] for job in client.get("/api/jobs?view=hidden").json()["items"]}
    assert "senior" in hidden["Senior Developer"] and "We cannot sponsor" in hidden["Developer"]


def test_a_second_search_updates_known_jobs_and_keeps_their_stage(client, discover):
    discover(advert(1))
    client.post("/api/applications", json={"job_uid": UID, "stage": "applied"})
    run = discover(advert(1, description="Python. We sponsor visas.", closes=day(5)))
    assert (run["added"], run["updated"]) == (0, 1)
    job = client.get(f"/api/jobs/{UID}").json()
    assert (job["status"], job["sponsorship"], job["closes"]) == ("applied", "offers", day(5))


def test_a_shorter_copy_never_replaces_the_full_advert(client, discover):
    discover(advert(1, description="The whole advert."))
    discover(advert(1, description="The whole...", full_text=False))
    assert client.get(f"/api/jobs/{UID}").json()["description"] == "The whole advert."


def test_failures_are_recorded(client, discover, boards):
    assert discover(advert(1), problems=["Reed: HTTP 500"])["status"] == "partial"
    boards.error = RuntimeError("every job source failed")
    run = discover()
    assert run["status"] == "failed" and run["problems"] == ["every job source failed"]
    boards.error = KeyError("secret detail")
    run = discover()
    assert run["status"] == "failed" and "secret" not in run["problems"][0]


def test_only_one_search_runs_at_a_time(client, monkeypatch):
    from backend.services import discovery
    monkeypatch.setattr(discovery, "execute", lambda *args: None)
    body = {**client.get("/api/searches").json()[0], "lever_sites": ["acme"]}
    client.put("/api/searches/1", json=body)
    assert client.post("/api/jobs/search", json={"search_id": 1}).status_code == 202
    assert client.post("/api/jobs/search", json={"search_id": 1}).status_code == 409


def test_a_search_only_uses_the_sources_it_selects(client, discover, boards, monkeypatch):
    monkeypatch.setenv("REED_API_KEY", "k")
    discover(advert(1), sources=["greenhouse", "lever"], location="Leeds")
    assert boards.settings.sources == ["greenhouse"]
    assert boards.settings.board_locations == ["Leeds", "United Kingdom", "UK"]


def test_the_engine_skips_sources_that_are_not_selected(monkeypatch):
    from jobhunt_core.config import Settings
    monkeypatch.setenv("REED_API_KEY", "k")
    monkeypatch.setattr(sources, "fetch_reed", lambda *args: pytest.fail("Reed was not selected"))
    monkeypatch.setattr(sources, "fetch_lever", lambda *args: [])
    assert sources.fetch_all(Settings(sources=["lever"], lever_sites=["x"])) == ([], [])


# --- finding and sorting

def test_filters(client, discover):
    discover(
        advert(1, "Graduate Java Developer", description="Java and AWS. Hybrid working.", salary="£30,000 to £35,000"),
        advert(2, "Junior Web Developer", "Beta", "JavaScript. This is a fully remote role.", location="Leeds", posted=day(-20)),
        advert(3, "Developer", "Gamma", "Go, Rust. We sponsor visas.", salary="£300"),
    )
    assert titles(client, skill="java") == ["Graduate Java Developer"]  # and not JavaScript
    assert titles(client, q="beta javascript") == ["Junior Web Developer"]
    assert titles(client, location="leeds") == ["Junior Web Developer"]
    assert titles(client, level="graduate") == ["Graduate Java Developer"]
    assert titles(client, work_mode="hybrid") == ["Graduate Java Developer"]
    assert titles(client, sponsorship="offers") == ["Developer"]
    assert titles(client, licensed=True) == ["Graduate Java Developer"]
    assert titles(client, salary_min=32000) == ["Graduate Java Developer"]
    assert "Junior Web Developer" not in titles(client, days=7)
    assert titles(client, q="100%") == [] and titles(client, q="_") == []  # wildcards are plain text
    assert client.get("/api/jobs?page_size=2").json()["total"] == 3
    assert len(titles(client, page_size=2, page=2)) == 1


def test_save_hide_and_restore(client, discover):
    discover(advert(1), advert(2, "Senior Developer"))
    client.post(f"/api/jobs/{UID}/save", json={"saved": True})
    assert titles(client, view="saved") == ["Graduate Developer"]
    client.post(f"/api/jobs/{UID}/hide", json={"hidden": True})
    assert titles(client) == []
    client.post("/api/jobs/greenhouse:acme:2/hide", json={"hidden": False})
    assert titles(client) == ["Senior Developer"]


def test_unsafe_links_are_dropped(client, discover):
    discover(advert(1, url="javascript:alert(1)"))
    assert client.get(f"/api/jobs/{UID}").json()["url"] == ""


# --- sponsorship

def test_sponsorship_shows_evidence_and_does_not_overclaim(client, discover):
    discover(advert(1), advert(2, description="We sponsor visas.", company="Nobody", full_text=False))
    silent = client.get(f"/api/jobs/{UID}").json()["sponsorship_detail"]
    assert (silent["label"], silent["licence"]) == ("Sponsorship not mentioned", "licensed")
    assert any("does not mean it will" in text for text in silent["cautions"])
    offered = client.get("/api/jobs/greenhouse:acme:2").json()["sponsorship_detail"]
    assert (offered["evidence"], offered["confidence"], offered["licence"]) == ("We sponsor visas.", "medium", "not found")


def test_recheck_reports_a_register_problem(client, discover, monkeypatch):
    discover(advert(1))
    monkeypatch.setattr(register, "refresh", lambda path, force=False: "Sponsor register: offline")
    result = client.post(f"/api/jobs/{UID}/sponsorship-check").json()
    assert result["problems"] == ["Sponsor register: offline"] and result["job"]["licence"] == "licensed"


def test_recheck_fetches_the_full_reed_advert(client, discover, monkeypatch):
    discover(advert(9, source="reed", full_text=False))
    monkeypatch.setenv("REED_API_KEY", "k")
    monkeypatch.setattr(sources, "request_json", lambda *args: {"jobDescription": "<p>Python.</p><p>We cannot sponsor visas.</p>"})
    job = client.post("/api/jobs/reed:9/sponsorship-check").json()["job"]
    assert job["full_text"] and job["sponsorship"] == "refuses"


def test_employer_lookup(client):
    assert client.get("/api/sponsors/check?company=Acme").json()["licence"] == "licensed"


# --- applications

def test_an_application_moves_through_stages_with_a_timeline(client, discover):
    discover(advert(1))
    assert client.post("/api/applications", json={"job_uid": UID}).status_code == 201
    assert client.post("/api/applications", json={"job_uid": UID}).status_code == 409
    assert titles(client) == []  # it has left the list of jobs to review
    moved = client.patch(f"/api/applications/{UID}", json={"stage": "applied"}).json()
    assert moved["applied_on"] == day()
    changed = client.patch(f"/api/applications/{UID}", json={
        "stage": "interview", "interview_at": f"{day(3)}T14:30", "contact_name": "Sam"}).json()
    assert changed["interview_at"] == f"{day(3)}T14:30"
    client.post(f"/api/applications/{UID}/notes", json={"text": "Good call"})
    texts = [entry["text"] for entry in client.get(f"/api/applications/{UID}").json()["timeline"]]
    assert {"discovered", "shortlisted", "applied", "interview", "Note added", "Contact name set to Sam"} <= set(texts)
    cleared = client.patch(f"/api/applications/{UID}", json={"interview_at": None}).json()
    assert cleared["interview_at"] is None and cleared["contact_name"] == "Sam"


def test_an_application_can_go_back_to_discovered(client, discover):
    discover(advert(1))
    client.post("/api/applications", json={"job_uid": UID})
    assert client.patch(f"/api/applications/{UID}", json={"stage": "discovered"}).json() is None
    assert client.get("/api/applications").json() == [] and titles(client) == ["Graduate Developer"]


def test_a_removed_application_no_longer_reminds_you(client, discover):
    discover(advert(1))
    client.post("/api/applications", json={"job_uid": UID})
    client.post(f"/api/applications/{UID}/follow-ups", json={"due_on": day(1), "note": "Call"})
    assert client.get("/api/dashboard").json()["metrics"]["follow_ups"] == 1
    client.patch(f"/api/applications/{UID}", json={"stage": "discovered"})
    assert client.get("/api/dashboard").json()["metrics"]["follow_ups"] == 0


def test_a_job_found_elsewhere_can_be_added(client):
    job = {"title": "Graduate Engineer", "company": "Acme", "description": "We sponsor visas. C++ and Linux."}
    created = client.post("/api/applications", json={"job": job, "stage": "applied"}).json()
    assert (created["source"], created["sponsorship"], created["licence"]) == ("manual", "offers", "licensed")
    bad = client.post("/api/applications", json={"job": {**job, "url": "javascript:alert(1)"}})
    assert bad.status_code == 422


@pytest.mark.parametrize("change", [{"stage": "hired"}, {"deadline": "soon"}, {"title": "x"}])
def test_invalid_changes_are_refused(client, discover, change):
    discover(advert(1))
    client.post("/api/applications", json={"job_uid": UID})
    assert client.patch(f"/api/applications/{UID}", json=change).status_code == 422


def test_dashboard_dates_and_follow_ups(client, discover):
    discover(advert(1), advert(2, "Second Developer", closes=day(2)))
    client.post("/api/applications", json={"job_uid": UID, "stage": "applied"})
    client.patch(f"/api/applications/{UID}", json={"applied_on": day(-20)})
    detail = client.post(f"/api/applications/{UID}/follow-ups", json={"due_on": day(-1), "note": "Email Sam"}).json()
    client.post("/api/jobs/greenhouse:acme:2/save", json={"saved": True})
    data = client.get("/api/dashboard").json()
    assert (data["metrics"]["submitted"], data["metrics"]["follow_ups"]) == (1, 1)
    assert [item["kind"] for item in data["attention"]] == ["no reply", "follow-up"]
    assert [(item["kind"], item["date"]) for item in data["upcoming"]] == [("deadline", day(2))]
    assert sum(week["applications"] for week in data["activity"]) == 1
    client.patch(f"/api/follow-ups/{detail['follow_ups'][0]['id']}", json={"done": True})
    assert client.get("/api/dashboard").json()["metrics"]["follow_ups"] == 0


# --- safety

def test_other_websites_cannot_use_the_api(client):
    assert client.post("/api/jobs/search", json={"search_id": 1}, headers={"Origin": "https://evil.test"}).status_code == 403
    assert client.get("/api/health", headers={"Host": "evil.test"}).status_code == 400
    assert client.get("/api/health", headers={"Origin": "http://localhost:5173"}).status_code == 200


def test_settings_never_return_a_key(client, monkeypatch):
    monkeypatch.setenv("REED_API_KEY", "top-secret")
    response = client.get("/api/settings")
    assert "top-secret" not in response.text
    assert {item["name"]: item["ready"] for item in response.json()["sources"]}["reed"] is True


def test_board_names_cannot_change_the_address(client):
    body = {**client.get("/api/searches").json()[0], "greenhouse_boards": ["../x?y"]}
    assert client.put("/api/searches/1", json=body).status_code == 422


def test_the_last_search_cannot_be_deleted(client):
    assert client.delete("/api/searches/1").status_code == 409
    body = client.get("/api/searches").json()[0]
    created = client.post("/api/searches", json=body)
    assert created.status_code == 201 and client.delete(f"/api/searches/{created.json()['id']}").status_code == 204


def test_register_download_failure_keeps_the_search_going(client, discover, monkeypatch):
    monkeypatch.setattr(register, "refresh", lambda path, force=False: "Sponsor register: offline")
    run = discover(advert(1))
    assert (run["status"], run["added"]) == ("partial", 1)


def test_reed_detail_failure_keeps_the_job(client, discover, monkeypatch):
    def fail(*args):
        raise RequestFailed("HTTP 500")
    monkeypatch.setattr(sources, "add_full_text", fail)
    run = discover(advert(9, source="reed", full_text=False))
    assert (run["status"], run["added"]) == ("partial", 1)
