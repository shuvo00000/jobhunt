import io
import json
import zipfile

import pytest
from docx import Document as WordDocument

from backend.services.cv_reader import read_cv
from backend.services.files import read_upload
from backend.services.grounding import borrowed, copied, new_words, unsupported
from backend.tests import cvs
from backend.tests.conftest import advert
from backend.tests.test_ai import model  # noqa: F401  (a fixture)
from backend.tests.test_api import UID
from backend.tests.test_matching import PROFILE, save

ME = {**PROFILE, "name": "Sam Lee", "email": "sam@example.test", "summary": "Graduate who enjoys backend services."}


def send(client, name, data, **form):
    return client.post("/api/documents/upload", files={"file": (name, data)}, data=form)


def write(client, kind="cv", use_ai=False):
    return client.post(f"/api/jobs/{UID}/documents", json={"kind": kind, "use_ai": use_ai})


# --- reading CVs

@pytest.mark.parametrize("make, name", [(cvs.word, "cv.docx"), (cvs.pdf, "cv.pdf")])
def test_a_cv_becomes_profile_suggestions(make, name):
    found = read_cv(read_upload(name, make(cvs.MODERN))[1])
    assert (found["name"], found["email"], found["phone"], found["website"]) == ("Amira Khan", "amira.khan@example.test", "07700 900123", "https://github.com/amirak")
    assert [(job["title"], job["employer"], job["dates"]) for job in found["employment"]] == [
        ("Software Engineering Intern", "Acme Ltd", "Jun 2025 to Sep 2025"), ("Barista", "Corner Cafe", "Oct 2023 - May 2025")]
    assert found["employment"][0]["description"] == "Built a REST API in Python and FastAPI used by 3 internal teams"
    assert [(item["name"], item["skills"]) for item in found["projects"]] == [("Trip Planner", ["PostgreSQL", "React", "TypeScript"]), ("Chess Engine (C++)", ["C++"])]
    degree, school = found["education"]
    assert (degree["level"], degree["subject"], degree["institution"], degree["grade"], degree["end_year"]) == (
        "bachelor", "Computer Science", "University of Example", "First Class Honours", 2026)
    assert "Algorithms, Databases" in degree["details"] and school["level"] == "school"
    assert found["certifications"] == ["AWS Certified Cloud Practitioner (2025)"]


def test_a_plain_layout_is_read_too():
    found = read_cv(read_upload("cv.pdf", cvs.pdf(cvs.PLAIN))[1])
    assert found["name"] == "JOHN SMITH"
    assert [(job["title"], job["employer"]) for job in found["employment"]] == [("Helpdesk Technician", "Example Services"), ("Volunteer IT Tutor", "Age Example")]
    assert [(item["level"], item["subject"], item["grade"]) for item in found["education"]] == [
        ("master", "Cyber Security", "Merit"), ("bachelor", "Electronic Engineering", "2:1")]


def test_reading_an_upload_saves_nothing(client):
    document = send(client, "My CV.docx", cvs.word(cvs.MODERN)).json()
    found = client.get(f"/api/documents/{document['id']}/profile").json()
    assert found["name"] == "Amira Khan"
    assert client.get("/api/profile").json()["name"] == ""


# --- uploads

def zip_of(**files):
    output = io.BytesIO()
    with zipfile.ZipFile(output, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, data in files.items():
            archive.writestr(name.replace("__", "/"), data)
    return output.getvalue()


@pytest.mark.parametrize("name, data, reason", [
    ("cv.exe", b"MZ", "PDF or a Word"), ("cv.pdf", b"", "empty"), ("cv.pdf", b"<html>", "not a real PDF"), ("cv.pdf", b"%PDF-1.7 broken", "damaged"),
    ("cv.docx", b"PK not a zip", "damaged"), ("cv.docx", zip_of(a="x"), "not a real Word"), ("cv.pdf", b"%PDF-" + b"0" * 5_300_000, "5 MB"),
    ("cv.docx", zip_of(**{"word/document.xml": "x"}, big=b"0" * 60_000_000), "too large when unpacked"),
])
def test_unsafe_or_broken_files_are_refused(client, folder, name, data, reason):
    response = send(client, name, data)
    assert response.status_code == 422 and reason in response.json()["detail"]
    assert client.get("/api/documents").json() == [] and not (folder / "data" / "documents").exists()


def test_the_original_is_kept_exactly_and_its_name_cannot_choose_a_folder(client, folder):
    data = cvs.pdf(cvs.PLAIN)
    document = send(client, "../../evil/My CV.pdf", data).json()
    assert document["file_name"] == "My CV.pdf"
    (stored,) = (folder / "data" / "documents").iterdir()
    assert stored.read_bytes() == data and "evil" not in str(stored)
    download = client.get(f"/api/documents/{document['id']}/file")
    assert download.content == data and "attachment" in download.headers["content-disposition"]
    assert client.put(f"/api/documents/{document['id']}", json={"title": "x", "content": {}}).status_code == 409
    client.delete(f"/api/documents/{document['id']}")
    assert not stored.exists()


def test_a_file_can_be_attached_to_an_application(client, discover):
    discover(advert(1))
    client.post("/api/applications", json={"job_uid": UID})
    send(client, "offer.pdf", cvs.pdf("An offer"), job_uid=UID)
    assert [item["title"] for item in client.get("/api/documents", params={"job_uid": UID}).json()] == ["offer"]
    assert "File attached: offer.pdf" in [entry["text"] for entry in client.get(f"/api/applications/{UID}").json()["timeline"]]
    assert send(client, "a.pdf", cvs.pdf("x"), job_uid="nope").status_code == 404


# --- writing

def test_documents_need_a_profile(client, discover):
    discover(advert(1))
    assert write(client).status_code == 400


def test_a_cv_puts_what_the_job_asks_for_first(client, discover):
    discover(advert(1, description="Experience with Docker and Rust."))
    save(client, **{**ME, "projects": [{"name": "Garden site", "description": "A site in PHP."}, *PROFILE["projects"]]})
    cv = write(client).json()
    assert (cv["status"], cv["written_by"], cv["warnings"]) == ("draft", "rules", [])
    assert [item["title"] for item in cv["content"]["projects"]] == ["Shop API", "Garden site"]
    assert cv["content"]["skills"][0] == "Docker" and "Rust" not in cv["content"]["skills"]
    assert cv["content"]["projects"][0]["points"] == ["An API in Python with Docker."]
    tips = client.get(f"/api/jobs/{UID}/cv-advice").json()
    assert any(tip.startswith("Rust is asked for") and "only if you have really used it" in tip for tip in tips)


def test_a_letter_without_ai_uses_only_facts(client, discover):
    discover(advert(1, description="Experience with Python and Docker."))
    save(client, **ME)
    letter = write(client, "letter").json()
    assert "Shop API" in letter["content"]["body"] and "Graduate Developer role at Acme Ltd" in letter["content"]["body"]
    assert letter["warnings"] == []


def test_only_an_approved_document_can_be_downloaded(client, discover):
    discover(advert(1, description="Python."))
    save(client, **ME)
    cv = write(client).json()
    path = f"/api/documents/{cv['id']}"
    assert client.get(f"{path}/export").status_code == 409
    assert client.post(f"{path}/approve", json={}).json()["status"] == "approved"
    word = client.get(f"{path}/export?format=docx")
    text = "\n".join(paragraph.text for paragraph in WordDocument(io.BytesIO(word.content)).paragraphs)
    assert "Sam Lee" in text and "Shop API" in text and 'filename="Sam Lee - CV - Acme Ltd.docx"' in word.headers["content-disposition"]
    pdf = client.get(f"{path}/export?format=pdf").content
    assert "Sam Lee" in read_upload("x.pdf", pdf)[1]
    changed = {**cv["content"], "summary": "Something else."}
    assert client.put(path, json={"title": "CV", "content": changed}).json()["status"] == "draft"
    assert client.get(f"{path}/export").status_code == 409


def test_unsupported_claims_must_be_confirmed(client, discover):
    discover(advert(1, description="Kubernetes and Python."))
    save(client, **ME)
    cv = write(client).json()
    path = f"/api/documents/{cv['id']}"
    cv["content"]["projects"][0]["points"].append("Ran Kubernetes for 5000 users at Google")
    cv["content"]["skills"].append("Kubernetes")
    warnings = " ".join(client.put(path, json={"title": "CV", "content": cv["content"]}).json()["warnings"])
    assert all(word in warnings for word in ("Kubernetes", "5000", "Google"))
    assert client.post(f"{path}/approve", json={}).status_code == 409
    assert client.post(f"{path}/approve", json={"accept_warnings": True}).json()["status"] == "approved"


def test_a_page_of_awkward_text_can_be_exported(client, discover):
    discover(advert(1, company="A/B: <Co> \u0141\u00f3d\u017a", description="Python."))
    save(client, **ME)
    cv = write(client).json()
    cv["content"].update(name="S\u00e1m O'Neill \u0141", summary="Bad\x00 control \x0b characters & <b>tags</b> " + "long" * 200)
    path = f"/api/documents/{cv['id']}"
    assert client.put(path, json={"title": "CV", "content": cv["content"]}).status_code == 200
    client.post(f"{path}/approve", json={"accept_warnings": True})
    for kind in ("docx", "pdf"):
        assert client.get(f"{path}/export?format={kind}").status_code == 200
    bad = {**cv["content"], "projects": [{"title": "x", "link": "javascript:alert(1)"}]}
    assert client.put(path, json={"title": "CV", "content": bad}).status_code == 422


# --- writing with a model

def test_a_model_may_reword_but_not_add(client, discover, model):  # noqa: F811
    discover(advert(1, description="Experience with Python and Kubernetes. Distributed query processing."))
    save(client, **{**ME, "projects": [{"name": "Shop API", "description": "An API in Python with Docker.\nTests that run on each change.\nA page that lists orders."}]})
    model.answer = json.dumps({"summary": "Graduate with experience in backend services.", "lines": [
        {"id": "L1", "text": "Built an API in Python with Docker"}, {"id": "L2", "text": "Wrote tests that run on each change, saving 40% of time"},
        {"id": "L3", "text": "Developed a distributed page that lists orders"}]})
    cv = write(client, use_ai=True).json()
    assert cv["content"]["projects"][0]["points"] == ["Built an API in Python with Docker", "Tests that run on each change.", "A page that lists orders."]
    assert cv["content"]["summary"] == ME["summary"]  # "enjoys" must not become "experience in"
    assert cv["written_by"] == "llama3.1:8b" and "1 line was reworded." in cv["notes"] and cv["notes"][1].startswith("3 suggested")
    assert "sam@example.test" not in json.dumps(model.requests) and "Sam Lee" not in json.dumps(model.requests)


def test_a_letter_loses_sentences_that_are_not_true(client, discover, model):  # noqa: F811
    discover(advert(1, description="Experience with Python. You will improve distributed query processing in our storage engine."))
    save(client, **ME)
    model.answer = json.dumps({
        "opening": "I am applying for the Graduate Developer role at Acme Ltd. The work improves distributed query processing.",
        "evidence": "In my final-year project, Shop API, I built an API in Python with Docker. I have a clear view of distributed query processing and storage engines. "
                    "I also used Kubernetes. I have 6 years of practice.",
        "closing": "I look forward to hearing from you."})
    letter = write(client, "letter", use_ai=True).json()
    assert letter["content"]["body"] == (
        "I am applying for the Graduate Developer role at Acme Ltd. The work improves distributed query processing.\n\n"
        "In my project, Shop API, I built an API in Python with Docker.\n\nI look forward to hearing from you.")
    assert letter["notes"] == ["3 sentences were removed for saying something that is not in your profile."] and letter["warnings"] == []


def test_a_letter_does_not_say_the_same_thing_twice(client, discover, model):  # noqa: F811
    discover(advert(1, description="Experience with Python."))
    save(client, **ME)
    model.answer = json.dumps({"opening": "I am applying for the Graduate Developer role at Acme Ltd.", "closing": "I look forward to hearing from you.",
                               "evidence": "In my project, Shop API, I built an API in Python with Docker. I built an API in Python with Docker. I built an API in Python with Docker."})
    letter = write(client, "letter", use_ai=True).json()
    assert letter["content"]["body"].count("I built an API") == 1 and letter["notes"] == []


def test_a_letter_with_nothing_true_left_is_not_kept(client, discover, model):  # noqa: F811
    discover(advert(1, description="Python."))
    save(client, **ME)
    model.answer = json.dumps({"opening": "Hello.", "evidence": "I am an expert in Kubernetes.", "closing": "Bye."})
    assert write(client, "letter", use_ai=True).status_code == 502
    assert client.get("/api/documents").json() == []


# --- the checker itself

def test_what_the_checker_notices():
    source = "Built an API in Python for 3 teams at Acme."
    assert unsupported("Built an API in Python for 3 teams at Acme.", source) == []
    assert unsupported("Led a team of 12 at Google using Rust, as an expert.", source) == [
        "the skill Rust", "the number 12", 'the claim "Led a team"', 'the claim "expert"', "the name Google"]
    assert new_words("Developed an API with Python", source) == [] and new_words("Built a scalable API", source) == ["scalable"]
    assert borrowed("I know query optimisers well.", source, "Work on query optimisers.") == ["query", "optimisers"]
    line = "You will work on query optimisers with a mentor who helps you grow."
    assert copied("As an engineer, you will work on query optimisers with a mentor.", line) and not copied("The work is on query optimisers.", line)
    assert borrowed("I would love to work on query optimisers.", source, "Work on query optimisers.") == []
