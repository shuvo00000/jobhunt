import json
from datetime import date

import pytest

from backend.services import interviews, mail, strategy
from backend.services.question_bank import BEHAVIOURAL, TECHNICAL
from backend.tests.conftest import advert
from backend.tests.test_agents import agents  # noqa: F401  (a fixture)
from backend.tests.test_ai import model  # noqa: F401  (a fixture)
from backend.tests.test_api import UID
from backend.tests.test_documents import ME
from backend.tests.test_matching import save

ADVERT = "Experience with Python, SQL or similar.\nExperience with Docker and Rust. Strong communication skills."
STORY = ("When I was working on the Shop API last year, orders were failing at night and nobody knew why. I read the logs and I found that two jobs ran at the same time, so I added a lock and wrote a test. "
         "In the end the failures went from 12 a week to none.")


@pytest.fixture
def practice(client, discover):
    discover(advert(1, "Junior Developer", description=ADVERT))
    save(client, **ME)
    return client.post("/api/interviews", json={"job_uid": UID, "count": 8}).json()


def test_questions_come_from_the_job_and_the_profile(client, practice):
    kinds = [item["kind"] for item in practice["questions"]]
    assert len(kinds) == 8 and set(kinds) == {"technical", "behavioural", "project"}
    texts = " ".join(item["text"] for item in practice["questions"])
    assert "Tell me about Shop API" in texts and {item["skill"] for item in practice["questions"] if item["kind"] == "technical"} >= {"Python", "Docker"}
    assert "pattern" not in json.dumps(practice)  # the answers are not given away


def test_the_guide_is_honest_about_gaps(client, practice):
    guide = client.get(f"/api/jobs/{UID}/interview").json()
    assert {item["skill"]: item["status"] for item in guide["topics"]} == {"Python": "have", "Docker": "have", "Rust": "missing"}
    assert guide["projects"][0]["name"] == "Shop API" and guide["ask_them"]


def test_outlines_use_the_profile_and_leave_the_rest_to_you(client, practice):
    story = next(item for item in practice["questions"] if item["kind"] == "behavioural")
    assert story["outline"][0] == "Situation: Shop API." and "An API in Python with Docker." in story["outline"][2] and "does not say" in story["outline"][1]


def test_an_answer_gets_feedback_and_is_saved(client, practice):
    question = next(item for item in practice["questions"] if item["skill"] == "Docker" and item["kind"] == "technical")
    path = f"/api/interviews/{practice['id']}/questions/{question['id']}"
    answer = "An image is a read-only template that you build once. A container is a running instance of that image, and you can start many of them from the same image at the same time without them getting in each other's way."
    given = next(item for item in client.post(path, json={"answer": answer}).json()["questions"] if item["id"] == question["id"])["feedback"]
    assert given["score"] == 4 and given["missing"] == ["data needs a volume to survive"]
    better = client.post(path, json={"answer": answer + " Data inside it is lost, so you keep it in a volume."}).json()
    assert next(item for item in better["questions"] if item["id"] == question["id"])["feedback"]["score"] == 5
    assert better["result"]["answered"] == 1 and client.get("/api/interviews").json()[0]["result"]["average"] == 5


def test_stories_are_judged_by_their_parts():
    question = {"kind": "behavioural", "skill": "Problem solving", "points": []}
    good = interviews.feedback(question, STORY)
    assert good["score"] == 5 and good["missing"] == [] and good["tips"] == []
    vague = interviews.feedback(question, "We are a good team and we like solving hard things together because we are motivated people who always give our best in everything we try to do each day at work, and that is what matters to us most of all.")
    assert vague["score"] <= 3 and any(item.startswith("Action") for item in vague["missing"]) and any("\"we\" more than \"I\"" in tip for tip in vague["tips"])
    assert interviews.feedback(question, "I fixed it.")["score"] == 1


def test_every_point_can_be_met():
    for name, bank in TECHNICAL.items():
        for text, points in bank:
            given = interviews.feedback({"kind": "technical", "skill": name, "points": [{"label": label, "pattern": pattern} for label, pattern in points]}, " ".join(label for label, _ in points) + " and" * 40)
            assert given["missing"] == [], text
    assert all(len(entry) == 2 for entry in BEHAVIOURAL.values())


def test_a_model_adds_questions_and_comments_but_not_the_score(client, discover, model):  # noqa: F811
    discover(advert(1, "Junior Developer", description=ADVERT))
    save(client, **ME)
    model.answer = json.dumps({"questions": ["How would you package a Python service with Docker for release?", "How do you use Kubernetes in production?", "Tell me"]})
    session = client.post("/api/interviews", json={"job_uid": UID, "count": 2, "use_ai": True}).json()
    assert [item["written_by"] for item in session["questions"]] == ["", "", "llama3.1:8b"]  # Kubernetes is not in the advert
    model.answer = json.dumps({"good": "You explained the cause.", "better": "Add a number.", "follow_up": "What did you try first?", "score": 1})
    path = f"/api/interviews/{session['id']}/questions/{session['questions'][0]['id']}"
    plain = client.post(path, json={"answer": STORY}).json()["questions"][0]["feedback"]
    given = client.post(path, json={"answer": STORY, "use_ai": True}).json()["questions"][0]["feedback"]
    assert given["comment"] == "You explained the cause. Add a number." and given["follow_up"] == "What did you try first?"
    assert given["score"] == plain["score"] and given["missing"] == plain["missing"]


def test_practice_needs_a_profile(client, discover):
    discover(advert(1))
    assert client.post("/api/interviews", json={"job_uid": UID}).status_code == 400


# --- outcomes and strategy

def apply(client, discover, results):
    """Send one application for each (source, stage)."""
    discover(*[advert(number, f"Role {number}", f"Company {number}", "Experience with Python.", source=source) for number, (source, _) in enumerate(results, 1)], sources=["greenhouse", "lever"])
    for number, (source, stage) in enumerate(results, 1):
        uid = f"{source}:{number}"
        client.post("/api/applications", json={"job_uid": uid, "stage": "applied"})
        if stage != "applied":
            client.patch(f"/api/applications/{uid}", json={"stage": stage})


def test_outcomes_count_what_was_reached_not_only_where_it_ended(client, discover):
    save(client, **ME)
    apply(client, discover, [("lever:a", "interview"), ("lever:a", "rejected"), ("greenhouse:a", "applied")])
    client.patch("/api/applications/lever:a:1", json={"stage": "rejected"})
    data = client.get("/api/analytics").json()
    assert (data["applications"], data["replies"], data["interviews"], data["offers"], data["waiting"]) == (3, 2, 1, 0, 1)
    assert all(not row["enough"] for group in data["groups"] for row in group["rows"])
    assert data["advice"][0]["title"] == "Keep sending applications"  # three prove nothing


def test_a_comparison_needs_enough_on_both_sides(client, discover):
    save(client, **ME)
    apply(client, discover, [("lever:a", "interview")] * 4 + [("lever:a", "rejected")] + [("greenhouse:a", "rejected")] * 5)
    titles = [item["title"] for item in client.get("/api/analytics").json()["advice"]]
    assert 'Source: do more with "lever"' in titles and "Practise interviews" in titles


def test_one_bad_practice_answer_is_not_a_pattern():
    results = {"applications": 6, "replies": 0, "interviews": 0, "offers": 0, "waiting": 6, "groups": []}
    weak = {"by_kind": {"technical": 1.0}, "counts": {"technical": 1}}
    assert strategy.advice(results, weak) == []
    assert strategy.advice(results, {**weak, "counts": {"technical": 3}})[0]["title"] == "Practise technical questions"


def test_a_job_moved_back_is_not_an_application(client, discover):
    save(client, **ME)
    apply(client, discover, [("lever:a", "applied")])
    client.patch("/api/applications/lever:a:1", json={"stage": "discovered"})
    assert client.get("/api/analytics").json()["applications"] == 0


def test_the_strategy_agent_and_the_interview_question(client, agents, discover):  # noqa: F811
    discover(advert(1, "Junior Developer", description=ADVERT))
    client.post("/api/applications", json={"job_uid": UID, "stage": "interview"})
    keep = {name: agents.schedule[name] for name in ("search_id", "repeat", "at", "every_hours", "options", "enabled")}
    weekly = client.post("/api/automation/schedules", json={**keep, "name": "Review", "workflow": "strategy"}).json()
    started = client.post(f"/api/automation/schedules/{weekly['id']}/run").json()
    agents.work()
    assert agents.run(started["id"])["status"] == "succeeded" and agents.run(started["id"])["summary"].startswith("First: ")
    agents.daily()
    (question,) = [item for item in agents.asked() if item["kind"] == "interview"]
    agents.answer(question["id"])
    agents.work()
    run = client.get("/api/agents/executions").json()[0]
    assert client.get(f"/api/interviews/{agents.run(run['id'])['practice_id']}").json()["job_uid"] == UID
    agents.daily()
    assert not [item for item in agents.asked() if item["kind"] == "interview"]


# --- email

@pytest.fixture
def inbox(client, discover):
    discover(advert(1, "Graduate Software Engineer", "Acme Ltd"), advert(2, "Data Analyst", "Beta Systems Limited", source="lever:b"))
    client.post("/api/applications", json={"job_uid": UID, "stage": "applied"})
    client.post("/api/applications", json={"job_uid": "lever:b:2", "stage": "interview"})
    return lambda text: client.post("/api/mail/read", json={"text": text}).json()


@pytest.mark.parametrize("text, stage, company", [
    ("Subject: Your application\nThank you for applying to Acme for the Graduate Software Engineer role. Unfortunately, we will not be progressing your application.", "rejected", "Acme Ltd"),
    ("Subject: Next steps at Acme\nPlease complete the online assessment on HackerRank.", "assessment", "Acme Ltd"),
    ("Subject: Acme invites you to an assessment\nAcme has invited you to take the following assessments: Numerical Reasoning.", "assessment", "Acme Ltd"),
    ("Subject: Acme next stage\nWe would like to invite you to a video interview.", "interview", "Acme Ltd"),
    ("Subject: Offer\nAfter your interview we are delighted to offer you the role of Data Analyst at Beta Systems.", "offer", "Beta Systems Limited"),
    ("From: jobs@betasystems.com\nSubject: Thanks\nThank you for applying to Beta Systems.", None, "Beta Systems Limited"),
])
def test_emails_are_matched_and_never_move_an_application_back(client, inbox, text, stage, company):
    found = inbox(text)
    assert found["stage"] == stage and found["matches"][0]["company"] == company
    assert client.get(f"/api/applications/{UID}").json()["stage"] == "applied"  # reading changes nothing


def test_an_email_about_something_else(inbox):
    assert inbox("Subject: Lunch\nAre you free for lunch on Friday?") == {"kind": "", "label": "Not recognised", "evidence": "", "matches": [], "stage": None, "date": None, "note": ""}


def test_dates_in_emails():
    sent = date(2026, 12, 20)
    assert mail._when(["Interview on Tuesday 5th January at 2pm"], sent) == "2027-01-05T14:00"
    assert mail._when(["Please finish by 12/01/2027"], sent) == "2027-01-12"
    assert mail._when(["We met on 3 December 2026"], sent) is None and mail._when(["31 February at 9am"], sent) is None


def test_a_saved_email_file_is_read():
    raw = ("From: Acme Careers <jobs@acme.test>\nSubject: =?utf-8?q?Interview_invitation?=\nDate: Sun, 20 Dec 2026 10:00:00 +0000\nMIME-Version: 1.0\nContent-Type: text/html; charset=utf-8\n\n"
           "<p>We would like to invite you to a video interview.</p>")
    message = mail.parse(raw)
    assert (message.subject, message.sent) == ("Interview invitation", date(2026, 12, 20)) and "<p>" not in message.text
