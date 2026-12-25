"""Agents, run step by step: `work` does in the test what the background worker does in the app."""

import json
from datetime import date, datetime, timedelta

import pytest
from sqlalchemy import select

from backend.agents import scheduler as clock
from backend.agents.agents import AGENTS
from backend.agents.orchestrator import MAX_RESTARTS
from backend.agents.tools import TOOLS, Context, Toolbox
from backend.models import AgentRun, AgentStep, Schedule
from backend.tests.conftest import advert
from backend.tests.test_ai import model  # noqa: F401  (a fixture)
from backend.tests.test_api import UID, day
from backend.tests.test_documents import ME
from backend.tests.test_matching import save
from jobhunt_core import register, sources

GOOD = advert(1, "Junior Developer", description="Experience with Python and Docker. A degree in Computer Science.")
OTHER = advert(2, "Head Chef", company="Cafe", description="Experience with Rust and Scala.")


@pytest.fixture
def agents(client, boards):
    """A profile, a search with a source, and a way to do all queued work."""
    save(client, **ME)
    search = client.get("/api/searches").json()[0]
    client.put(f"/api/searches/{search['id']}", json={**search, "greenhouse_boards": ["acme"]})
    boards.jobs = [GOOD, OTHER]

    class Agents:
        orchestrator, schedule = client.app.state.orchestrator, client.get("/api/automation").json()["schedules"][0]

        def work(self):
            while self.orchestrator.work_once():
                pass

        def daily(self):
            started = client.post(f"/api/automation/schedules/{self.schedule['id']}/run")
            assert started.status_code == 202, started.text
            self.work()
            return self.run(started.json()["id"])

        def prepare(self, **body):
            started = client.post(f"/api/jobs/{UID}/prepare", json=body)
            assert started.status_code == 202, started.text
            self.work()
            return self.run(started.json()["id"])

        def run(self, number):
            return client.get(f"/api/agents/executions/{number}").json()

        def asked(self):
            return client.get("/api/approvals").json()

        def answer(self, number, **body):
            return client.post(f"/api/approvals/{number}", json={"approve": True, **body})
    return Agents()


def statuses(run):
    return [(step["name"], step["status"], step["attempts"]) for step in run["steps"]]


# --- the daily workflow

def test_a_daily_run_finds_checks_scores_and_only_suggests(client, agents):
    run = agents.daily()
    assert run["status"] == "succeeded" and run["summary"] == "2 new jobs from 2 found. 1 suggestion. 0 follow-ups to consider."
    assert statuses(run) == [("discover", "succeeded", 1), ("sponsorship", "succeeded", 1), ("analyse", "succeeded", 1), ("manage", "succeeded", 1)]
    (question,) = agents.asked()
    assert question["title"] == "Shortlist Junior Developer at Acme Ltd" and "% match" in question["reason"]
    assert client.get(f"/api/jobs/{UID}").json()["status"] == "new"  # nothing has changed yet
    data = client.get("/api/dashboard").json()
    assert data["approvals"] == 1 and data["agent_runs"][0]["id"] == run["id"]


def test_yes_shortlists_and_no_is_remembered(client, agents):
    agents.daily()
    (question,) = agents.asked()
    assert agents.answer(question["id"]).json()["status"] == "approved"
    application = client.get(f"/api/applications/{UID}").json()
    assert application["stage"] == "shortlisted" and "Shortlisted from an agent's suggestion" in [entry["text"] for entry in application["timeline"]]
    assert agents.answer(question["id"]).status_code == 409  # answered already
    client.patch(f"/api/applications/{UID}", json={"stage": "discovered"})
    agents.daily()
    assert agents.asked() == []  # the same job is not suggested twice


def test_a_question_about_a_job_that_moved_on_changes_nothing(client, agents):
    agents.daily()
    client.post("/api/applications", json={"job_uid": UID, "stage": "interview"})
    assert agents.answer(agents.asked()[0]["id"]).json()["status"] == "expired"
    assert client.get(f"/api/applications/{UID}").json()["stage"] == "interview"


def test_options_limit_what_is_suggested(client, agents, boards):
    boards.jobs = [advert(1, "Junior Developer", description=GOOD["description"], salary="£20,000 to £22,000"), advert(3, "Junior Developer", "Beta", GOOD["description"], salary="£40,000")]
    schedule = agents.schedule
    client.put(f"/api/automation/schedules/{schedule['id']}", json={**{name: schedule[name] for name in ("name", "workflow", "search_id", "repeat", "at", "every_hours", "enabled")},
                                                                    "options": {"min_salary": 30000, "suggest": 5, "min_score": 50, "ai_reviews": 0}})
    agents.daily()
    assert [question["title"] for question in agents.asked()] == ["Shortlist Junior Developer at Beta"]


def test_follow_ups_are_suggested_once_and_created_on_yes(client, agents, discover):
    discover(advert(1))
    client.post("/api/applications", json={"job_uid": UID, "stage": "applied"})
    client.patch(f"/api/applications/{UID}", json={"applied_on": day(-20)})
    agents.daily()
    agents.daily()
    (question,) = [item for item in agents.asked() if item["kind"] == "follow_up"]
    agents.answer(question["id"])
    (planned,) = client.get(f"/api/applications/{UID}").json()["follow_ups"]
    assert planned["due_on"] == date.today().isoformat() and "Acme Ltd" in planned["note"]
    agents.daily()
    assert not [item for item in agents.asked() if item["kind"] == "follow_up"]


# --- when things go wrong

def test_a_source_that_recovers_is_retried(client, agents, boards, monkeypatch):
    calls = []

    def flaky(settings):
        calls.append(1)
        if len(calls) < 3:
            raise RuntimeError("every job source failed")
        return [dict(GOOD)], []
    monkeypatch.setattr(sources, "fetch_all", flaky)
    run = agents.daily()
    assert run["status"] == "succeeded" and statuses(run)[0] == ("discover", "succeeded", 3)
    assert "Attempt 1 did not work: every job source failed" in run["steps"][0]["log"][0]["text"]


def test_a_required_step_that_keeps_failing_stops_the_run_and_can_be_retried(client, agents, boards):
    boards.error = RuntimeError("every job source failed")
    run = agents.daily()
    assert (run["status"], run["summary"], statuses(run)) == ("failed", "every job source failed", [("discover", "failed", 3)])
    boards.error = None
    client.post(f"/api/agents/executions/{run['id']}/retry")
    agents.work()
    assert agents.run(run["id"])["status"] == "succeeded"


def test_an_optional_step_may_fail_without_stopping_the_rest(client, agents, monkeypatch):
    def broken(*args):
        raise KeyError("secret detail")
    monkeypatch.setitem(TOOLS, "check_sponsorship", broken)
    run = agents.daily()
    assert run["status"] == "partial" and dict((name, status) for name, status, _ in statuses(run)) == {
        "discover": "succeeded", "sponsorship": "failed", "analyse": "succeeded", "manage": "succeeded"}
    assert "secret" not in json.dumps(run) and "KeyError" in run["problems"][0]


def test_retrying_a_partial_run_repeats_what_built_on_the_problem(client, agents, monkeypatch):
    monkeypatch.setattr(register, "refresh", lambda path, force=False: "Sponsor register: offline")
    run = agents.daily()
    assert run["status"] == "partial" and "Sponsor register: offline" in run["problems"]
    monkeypatch.setattr(register, "refresh", lambda path, force=False: "")
    client.post(f"/api/agents/executions/{run['id']}/retry")
    agents.work()
    again = agents.run(run["id"])
    assert again["status"] == "succeeded" and [step["name"] for step in again["steps"]].count("analyse") == 2


def test_missing_things_are_explained_and_not_retried(client, agents):
    save(client, skills=[], projects=[], education=[])
    run = agents.daily()
    assert ("analyse", "failed", 1) in statuses(run) and any("profile has no skills" in problem for problem in run["problems"])


def test_a_run_goes_on_after_the_server_stopped(client, agents, boards):
    run = client.post(f"/api/automation/schedules/{agents.schedule['id']}/run").json()
    with client.app.state.database.session() as session:  # as if the power went during the second step
        row = session.get(AgentRun, run["id"])
        row.status, row.state = "running", {"discover": {"found": 9, "added": 4, "hidden": 0, "updated": 0, "new_uids": [], "problems": []}}
        session.add(AgentStep(run_id=row.id, name="sponsorship", agent="sponsorship", status="running", input={}, log=[], started_at="2026-12-25T08:00:00"))
        session.commit()
    boards.error = AssertionError("the finished step must not be done again")
    agents.orchestrator.recover()
    agents.work()
    done = agents.run(run["id"])
    assert done["status"] == "succeeded" and done["summary"].startswith("4 new jobs from 9 found")
    assert done["steps"][0]["error"] == "The server stopped during this step"


def test_a_run_that_keeps_stopping_the_server_is_given_up(client, agents):
    run = client.post(f"/api/automation/schedules/{agents.schedule['id']}/run").json()
    for _ in range(MAX_RESTARTS + 1):
        with client.app.state.database.session() as session:
            session.get(AgentRun, run["id"]).status = "running"
            session.commit()
        agents.orchestrator.recover()
    assert agents.run(run["id"])["status"] == "failed"


def test_runs_can_be_stopped(client, agents, monkeypatch):
    waiting = client.post(f"/api/automation/schedules/{agents.schedule['id']}/run").json()
    assert client.post(f"/api/automation/schedules/{agents.schedule['id']}/run").status_code == 409  # one at a time
    assert client.post(f"/api/agents/executions/{waiting['id']}/cancel").json()["status"] == "cancelled"
    assert client.post(f"/api/agents/executions/{waiting['id']}/cancel").status_code == 409
    original = TOOLS["check_sponsorship"]

    def stopped_by_the_person(ctx, uid):
        # This also proves that the browser can save something while a tool is working.
        assert client.post(f"/api/agents/executions/{ctx.run.id}/cancel").json()["status"] == "cancelling"
        return original(ctx, uid)
    monkeypatch.setitem(TOOLS, "check_sponsorship", stopped_by_the_person)
    run = agents.daily()
    assert run["status"] == "cancelled" and [step["name"] for step in run["steps"]] == ["discover", "sponsorship"]


# --- preparing an application

def test_preparing_drafts_documents_and_changes_nothing_else(client, agents, discover):
    discover(GOOD)
    run = agents.prepare()
    assert run["status"] == "succeeded" and len(run["documents"]) == 2 and run["summary"] == "2 drafts ready for you to check."
    assert {item["status"] for item in client.get("/api/documents").json()} == {"draft"}
    assert client.get(f"/api/jobs/{UID}").json()["status"] == "new"


def test_a_job_with_a_blocker_waits_for_an_answer(client, agents, discover):
    discover(advert(1, "Junior Developer", description="Python. We cannot sponsor visas."), need_sponsorship=False)
    save(client, **{**ME, "needs_sponsorship": True})
    run = agents.prepare()
    assert run["status"] == "waiting" and client.get("/api/documents").json() == []
    agents.orchestrator.recover()  # a restart does not lose the question
    (question,) = agents.asked()
    assert question["kind"] == "continue" and "sponsorship is not available" in question["reason"]
    agents.answer(question["id"])
    agents.work()
    assert agents.run(run["id"])["status"] == "succeeded" and len(client.get("/api/documents").json()) == 2
    second = agents.prepare()
    agents.answer(agents.asked()[0]["id"], approve=False)
    assert agents.run(second["id"])["status"] == "cancelled" and len(client.get("/api/documents").json()) == 2


def test_stopping_a_waiting_run_withdraws_its_question(client, agents, discover):
    discover(advert(1, "Junior Developer", description="Python. At least 6 years of experience."), max_years=20)
    run = agents.prepare()
    assert len(agents.asked()) == 1
    client.post(f"/api/agents/executions/{run['id']}/cancel")
    assert agents.asked() == []


def test_shortlisting_can_start_the_preparation(client, agents):
    agents.daily()
    agents.answer(agents.asked()[0]["id"], prepare=True)
    agents.work()
    assert client.get(f"/api/applications/{UID}").json()["stage"] == "shortlisted"
    assert {item["kind"] for item in client.get("/api/documents").json()} == {"cv", "letter"}


def test_without_a_model_your_own_words_are_used_and_you_are_told(client, agents, discover):
    discover(GOOD)
    run = agents.prepare(use_ai=True)
    assert run["status"] == "partial" and "No AI model was available" in run["problems"][0] and len(run["documents"]) == 2


def test_a_failing_model_does_not_stop_the_documents(client, agents, discover, model):  # noqa: F811
    discover(GOOD)
    model.answer = "nonsense"
    run = agents.prepare(use_ai=True)
    assert run["status"] == "partial" and len(run["documents"]) == 2
    assert {item["written_by"] for item in client.get("/api/documents").json()} == {"rules"}


def test_the_best_suggestions_get_an_ai_review(client, agents, model):  # noqa: F811
    run = agents.daily()
    assert run["status"] == "succeeded" and "It has an AI review" in agents.asked()[0]["reason"]
    assert client.get(f"/api/jobs/{UID}").json()["ai_review"]["model"] == "llama3.1:8b"


# --- limits

def test_an_agent_can_use_only_its_own_tools(client):
    box = Toolbox(Context(None, None, None, None, None), AGENTS["sponsorship"].tools)
    with pytest.raises(PermissionError):
        box.propose("shortlist", UID, "", "", {})
    for agent in AGENTS.values():
        assert set(agent.tools) <= set(TOOLS)


def test_agents_are_described_with_their_tools(client):
    listed = {agent["name"]: agent for agent in client.get("/api/agents").json()}
    assert len(listed) == 7 and listed["discovery"]["tools"] == ["Search the job boards with a saved search, and store what is new"]


# --- schedules

def set_schedule(client, agents, **changes):
    keep = {name: agents.schedule[name] for name in ("name", "workflow", "search_id", "repeat", "at", "every_hours", "options", "enabled")}
    response = client.put(f"/api/automation/schedules/{agents.schedule['id']}", json={**keep, **changes})
    assert response.status_code == 200, response.text
    return response.json()


def tick(client, days):
    return client.app.state.scheduler.tick(datetime.now() + timedelta(days=days))


def test_nothing_is_scheduled_until_you_switch_it_on(client, agents):
    assert agents.schedule["enabled"] is False and agents.schedule["next_run_at"] is None
    assert tick(client, 30) == 0


def test_a_schedule_runs_when_due_and_catches_up_only_once(client, agents):
    schedule = set_schedule(client, agents, enabled=True, repeat="daily", at="07:15")
    assert schedule["next_run_at"].endswith("07:15:00")
    assert tick(client, 0) == 0
    assert tick(client, 5) == 1  # five days were missed, and it runs once
    assert tick(client, 5) == 0
    agents.work()
    run = client.get("/api/agents/executions").json()[0]
    assert (run["trigger"], run["title"], run["status"]) == ("schedule", "Morning search", "succeeded")


def test_pausing_stops_every_schedule_and_missed_times_are_not_made_up(client, agents):
    set_schedule(client, agents, enabled=True, repeat="hours", every_hours=2)
    client.put("/api/automation", json={"paused": True})
    assert tick(client, 3) == 0
    with client.app.state.database.session() as session:
        session.scalar(select(Schedule)).next_run_at = "2020-01-01T00:00:00"
        session.commit()
    resumed = client.put("/api/automation", json={"paused": False}).json()
    assert resumed["schedules"][0]["next_run_at"] > datetime.now().isoformat()
    assert tick(client, 0) == 0


@pytest.mark.parametrize("change", [{"at": "25:00"}, {"repeat": "yearly"}, {"every_hours": 0}, {"search_id": 99}, {"options": {"suggest": 99}}, {"workflow": "prepare"}])
def test_invalid_schedules_are_refused(client, agents, change):
    keep = {name: agents.schedule[name] for name in ("name", "workflow", "search_id", "repeat", "at", "every_hours", "options", "enabled")}
    assert client.put(f"/api/automation/schedules/{agents.schedule['id']}", json={**keep, **change}).status_code == 422


def test_a_schedule_whose_search_was_deleted_says_so(client, agents):
    search = client.get("/api/searches").json()[0]
    client.post("/api/searches", json=search)
    client.delete(f"/api/searches/{search['id']}")
    run = agents.daily()
    assert run["status"] == "failed" and run["summary"] == "The saved search no longer exists"


@pytest.mark.parametrize("repeat, after, expected", [
    ("weekdays", "2026-12-25T09:00", "2026-12-28T08:00:00"), ("weekly", "2026-12-28T08:00", "2026-12-28T08:00:00"),
    ("daily", "2026-12-25T07:59", "2026-12-25T08:00:00"), ("hours", "2026-12-25T09:00", "2026-12-25T15:00:00"),
])
def test_next_times(repeat, after, expected):
    assert clock.next_time(Schedule(repeat=repeat, at="08:00", every_hours=6), datetime.fromisoformat(after)) == expected


def test_the_background_worker_does_the_same(boards, folder):
    """The real threads, once, because the other tests do their work by hand."""
    import time

    from fastapi.testclient import TestClient

    from backend.app import create_app
    boards.jobs = [dict(GOOD)]
    with TestClient(create_app(folder / "jobs.db", folder / "register.csv", folder / "none"), base_url="http://127.0.0.1") as client:
        save(client, **ME)
        search = client.get("/api/searches").json()[0]
        client.put(f"/api/searches/{search['id']}", json={**search, "greenhouse_boards": ["acme"]})
        run = client.post("/api/automation/schedules/1/run").json()
        for _ in range(100):
            if (found := client.get(f"/api/agents/executions/{run['id']}").json())["finished_at"]:
                break
            time.sleep(0.1)
    assert found["status"] == "succeeded"
