import json
from datetime import date, timedelta

import pytest

from backend.services.assistant import read_day, read_search, recognise
from backend.tests.conftest import advert
from backend.tests.test_agents import agents  # noqa: F401  (a fixture)
from backend.tests.test_ai import model  # noqa: F401  (a fixture)
from backend.tests.test_api import UID, day
from backend.tests.test_documents import ME
from backend.tests.test_matching import save

JOBS = [advert(1, "Graduate Software Engineer", "Acme Ltd", "Experience with Python and Rust. We sponsor visas."),
        advert(2, "Junior Data Analyst", "Beta", "Experience with SQL. This is a fully remote role.", location="Leeds"),
        advert(3, "Graduate Software Developer", "Gamma", "Experience with Python.")]


@pytest.fixture
def chat(client, discover):
    discover(*JOBS)
    save(client, **ME)

    class Chat:
        id = None

        def say(self, text, **more):
            response = client.post("/api/assistant/messages", json={"text": text, "conversation_id": self.id, **more})
            assert response.status_code == 200, response.text
            self.id = response.json()["id"]
            self.last = response.json()["messages"][-1]
            return self.last

        def confirm(self, yes=True):
            response = client.post(f"/api/assistant/messages/{self.last['id']}/action", json={"confirm": yes})
            return response.json()["messages"][-1]["action"] if response.status_code == 200 else response
    return Chat()


def shown(message):
    return [job["title"] for card in message["cards"] if card["type"] == "jobs" for job in card["jobs"]]


def lines(message):
    return [item["text"] for card in message["cards"] if card["type"] == "list" for item in card["items"]]


# --- understanding

@pytest.mark.parametrize("text, tool", [
    ("Find graduate software engineering jobs in London.", "search_jobs"), ("Find jobs that explicitly offer visa sponsorship.", "search_jobs"),
    ("Which opportunities are my strongest matches?", "search_jobs"), ("Why is this opportunity suitable for me?", "analyse_job"), ("Which skills am I missing?", "missing_skills"),
    ("Which applications need following up?", "follow_ups"), ("Prepare me for this interview.", "prepare_interview"), ("Generate a cover letter for this position.", "draft_document"),
    ("Analyse my recent application outcomes.", "outcomes"), ("What should I focus on this week?", "week_plan"), ("Does it sponsor visas?", "check_sponsorship"), ("Mark this as applied", "update_stage"),
    ("I got rejected by Acme", "update_stage"), ("remind me to call Sam on Friday", "plan_follow_up"), ("hello", "what_i_can_do"), ("what have I applied for?", "application_history"),
    ("list my interviews", "application_history"), ("Search the job boards for new jobs", "search_boards"), ("Is the second one a good match?", "analyse_job"), ("What is a semaphore?", ""),
    ("How do I answer salary questions?", ""), ("Have you sent my application?", "i_never_send"), ("apply for this job", "i_never_send"),
])
def test_requests_are_recognised_without_a_model(text, tool):
    assert recognise(text) == tool


def test_searches_are_read_from_a_sentence():
    found, _ = read_search("any junior or graduate embedded roles in Milton Keynes with sponsorship, over £35k from the last 2 weeks?", None)
    assert (found.level, found.location, found.sponsorship, found.salary_min, found.days, found.title) == ("graduate,junior", "Milton Keynes", "offers", 35000, 14, "embedded")
    assert read_search("remote Python jobs", None)[0].skill == "Python"


def test_days():
    today = date.today()
    assert read_day("call tomorrow") == today + timedelta(days=1) and read_day("in 2 weeks") == today + timedelta(days=14) and read_day("some time") is None
    assert read_day("on monday").weekday() == 0 and read_day("on monday") > today


# --- answers come from the data

def test_finding_jobs_and_talking_about_the_second_one(client, chat):
    found = chat.say("Find graduate software jobs in London")
    assert sorted(shown(found)) == ["Graduate Software Developer", "Graduate Software Engineer"] and found["text"].startswith("2 jobs found: graduate level, in London")
    second = shown(found)[1]
    why = chat.say("Why is the second one suitable for me?")
    assert why["text"].startswith(second) and "% match" in why["text"]
    assert chat.say("does it sponsor visas?")["text"].startswith(second)


def test_the_open_job_is_what_this_means(client, chat):
    missing = chat.say("Which skills am I missing for this job?", job_uid=UID)
    assert lines(missing) == ["Rust (asked for)"]
    assert lines(chat.say("which skills should I learn in general?"))[0].startswith("Rust: Named in")


def test_an_employer_can_be_named(client, chat):
    assert chat.say("why is the job at Beta right for me?")["text"].startswith("Junior Data Analyst at Beta")


def test_it_asks_when_it_is_unclear_which_job(client, chat):
    client.post("/api/applications", json={"job_uid": UID})
    question = chat.say("write a cover letter")
    assert question["text"].startswith("Which job do you mean?") and question["action"] is None
    assert "Acme" in chat.say("write a cover letter for the first one")["text"]


def test_nothing_found_offers_a_real_search(client, chat):
    none = chat.say("find senior jobs in Aberdeen")
    assert "None of the jobs" in none["text"] and none["action"]["kind"] == "search"


def test_everyday_questions(client, chat):
    assert "not sent an application" in chat.say("analyse my application outcomes")["text"]
    client.post("/api/applications", json={"job_uid": UID, "stage": "applied"})
    client.patch(f"/api/applications/{UID}", json={"applied_on": day(-20)})
    assert "No reply 20 days" in lines(chat.say("which applications need following up?"))[0]
    assert "1 sent, 0 with a reply" in chat.say("how is my search going?")["text"]
    assert any("Follow up on 1 silent application" in line for line in lines(chat.say("What should I focus on this week?")))
    assert shown(chat.say("show my applications")) == ["Graduate Software Engineer"]
    assert "Skills: Python" in lines(chat.say("what do you know about me?"))[0]


def test_without_a_profile_it_says_what_is_missing(client, discover):
    discover(*JOBS)
    reply = client.post("/api/assistant/messages", json={"text": "Which skills am I missing?"}).json()["messages"][-1]
    assert "need your profile" in reply["text"] and reply["cards"][0]["to"] == "/profile"


# --- nothing happens without a yes

def test_a_stage_changes_only_after_confirming(client, chat):
    offer = chat.say("mark the Acme job as applied")
    assert offer["action"]["label"] == "Move to applied" and client.get(f"/api/jobs/{UID}").json()["status"] == "new"
    assert chat.confirm()["result"] == "Moved to applied."
    assert client.get(f"/api/applications/{UID}").json()["stage"] == "applied"
    assert chat.confirm().status_code == 409


def test_turning_an_action_down(client, chat):
    chat.say("I got rejected by Acme")
    assert chat.confirm(False)["status"] == "declined" and client.get(f"/api/jobs/{UID}").json()["status"] == "new"


def test_reminders_documents_and_practice(client, chat):
    client.post("/api/applications", json={"job_uid": UID, "stage": "applied"})
    offer = chat.say("remind me to call Sam about the Acme job tomorrow")
    assert offer["action"]["details"]["due_on"] == day(1)
    chat.confirm()
    assert client.get(f"/api/applications/{UID}").json()["follow_ups"][0]["note"].startswith("To call Sam")
    chat.say("write a cover letter for it")
    done = chat.confirm()
    assert client.get(f"/api{done['to']}").json()["kind"] == "letter"
    chat.say("prepare me for this interview")
    assert client.get(f"/api{chat.confirm()['to']}").json()["job_uid"] == UID


def test_a_search_goes_through_the_agents(client, agents):  # noqa: F811
    reply = client.post("/api/assistant/messages", json={"text": "search the job boards"}).json()["messages"][-1]
    client.post(f"/api/assistant/messages/{reply['id']}/action", json={"confirm": True})
    agents.work()
    assert client.get("/api/agents/executions").json()[0]["status"] == "succeeded" and len(client.get("/api/approvals").json()) == 1


# --- with a model

def replies(model, *answers):  # noqa: F811
    """Let the stand-in give these answers one after another."""
    left = [json.dumps(item) for item in answers]

    class Answers:
        def __get__(self, *_):
            return left.pop(0) if left else "{}"
    model.answer = Answers()


def test_known_requests_never_reach_the_model(client, chat, model):  # noqa: F811
    chat.say("Which skills am I missing?")
    chat.say("find python jobs")
    assert model.requests == []


def test_the_model_may_only_pick_a_tool_from_the_list(client, chat, model):  # noqa: F811
    model.answer = json.dumps({"tool": "week_plan"})
    assert chat.say("ugh, this is all too much")["tool"] == "week_plan"
    assert "delete_everything" not in model.requests[0]["format"]["properties"]["tool"]["enum"]
    model.answer = json.dumps({"tool": "delete_everything", "answer": "A semaphore limits how many threads can enter."})
    reply = chat.say("What is a semaphore?")
    assert reply["written_by"] == "llama3.1:8b" and reply["text"] == "A semaphore limits how many threads can enter." and reply["tool"] == ""


def test_questions_for_advice_are_answered_and_not_turned_into_a_tool(client, chat, model):  # noqa: F811
    model.answer = json.dumps({"tool": "prepare_interview", "answer": "Give a range that you have checked."})
    assert chat.say("How should I answer when they ask about money?")["text"] == "Give a range that you have checked."
    assert len(model.requests) == 1


def test_a_model_cannot_claim_actions_or_invent_facts_about_you(client, chat, model):  # noqa: F811
    model.answer = json.dumps({"tool": "none", "answer": "I have sent your application. You have 7 years of Kubernetes. You could learn Kubernetes next. I will update your profile."})
    assert chat.say("tell me something encouraging")["text"] == "You could learn Kubernetes next."
    model.answer = json.dumps({"tool": "none", "answer": "I have booked your interview."})
    assert "without guessing" in chat.say("tell me something else")["text"]


def test_without_a_model_open_questions_are_answered_honestly(client, chat):
    reply = chat.say("What is a semaphore?")
    assert "need an AI model" in reply["text"] and reply["cards"][0]["type"] == "suggestions"


def test_conversations_are_kept_and_can_be_deleted(client, chat):
    chat.say("hello")
    assert [item["title"] for item in client.get("/api/assistant/conversations").json()] == ["hello"]
    client.delete(f"/api/assistant/conversations/{chat.id}")
    assert client.get(f"/api/assistant/conversations/{chat.id}").status_code == 404
