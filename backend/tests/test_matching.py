from backend.tests.conftest import advert
from backend.tests.test_api import UID, titles

PROFILE = {
    "skills": ["python", "MySQL", "cobol"], "target_titles": ["Junior Software Developer"], "locations": ["London"], "years_experience": 0,
    "education": [{"institution": "Example University", "level": "bachelor", "subject": "Computer Science", "grade": "2:1", "end_year": 2026}],
    "projects": [{"name": "Shop API", "description": "An API in Python with Docker.", "skills": ["fastapi"]}],
}


def save(client, **changes):
    response = client.put("/api/profile", json={**PROFILE, **changes})
    assert response.status_code == 200, response.text
    return response.json()


def match(client, uid=UID):
    return client.get(f"/api/jobs/{uid}").json()["match"]


def part(result, key):
    return next(item for item in result["parts"] if item["key"] == key)


def test_the_whole_profile_is_kept_and_replaced(client):
    saved = save(client, name="Sam", employment=[{"employer": "Cafe", "title": "Barista"}])
    assert saved["skills"] == ["Python", "MySQL", "cobol"] and saved["projects"][0]["skills"] == ["FastAPI"]
    again = client.get("/api/profile").json()
    assert (again["name"], again["education"][0]["subject"], again["employment"][0]["employer"]) == ("Sam", "Computer Science", "Cafe")
    assert save(client, projects=[])["projects"] == []
    assert client.put("/api/profile", json={**PROFILE, "projects": [{"name": "X", "url": "javascript:alert(1)"}]}).status_code == 422


def test_no_profile_means_no_score(client, discover):
    discover(advert(1))
    assert match(client) is None


def test_every_judgement_shows_its_evidence(client, discover):
    discover(advert(1, description="Experience with Python, PostgreSQL and Rust. Docker is a plus.\nA degree in Computer Science."))
    save(client)
    result = match(client)
    found = {item["skills"][0]: (item["level"], item["status"], item["evidence"]) for item in result["skills"]}
    assert found == {
        "Python": ("required", "have", ["Your skill list", "Shop API"]),
        "PostgreSQL": ("required", "related", ["You know MySQL, which is close to PostgreSQL"]),
        "Rust": ("required", "missing", []),
        "Docker": ("optional", "have", ["Shop API"]),  # shown by a project although it is not in the skill list
    }
    assert part(result, "skills")["score"] == round(100 * (1 + .5 + .4) / 3.4)
    assert "Shop API (Docker, Python)" in part(result, "projects")["detail"]
    assert part(result, "education")["score"] == 100
    assert result["why"] == "You have Python, Docker. Main gap: Rust."


def test_coursework_and_certifications_count_but_are_not_called_projects(client, discover):
    discover(advert(1, description="Experience with algorithms and AWS."))
    save(client, projects=[], certifications=["AWS Cloud Practitioner"], education=[{**PROFILE["education"][0], "details": "Algorithms, databases"}])
    result = match(client)
    assert {item["skills"][0]: item["evidence"] for item in result["skills"]} == {
        "Data structures and algorithms": ["Your bachelor studies"], "AWS": ["AWS Cloud Practitioner"]}
    assert part(result, "projects")["score"] is None


def test_a_choice_is_met_by_any_one_of_its_skills(client, discover):
    discover(advert(1, description="Proficiency in a language such as Java, Python or C++."))
    save(client)
    (only,) = match(client)["skills"]
    assert only["status"] == "have" and only["matched"] == ["Python"]


def test_few_named_skills_do_not_give_an_extreme_score(client, discover):
    discover(advert(1, description="Python."), advert(2, description="Rust."))
    save(client)
    assert part(match(client), "skills")["score"] == 67
    assert part(match(client, "greenhouse:acme:2"), "skills")["score"] == 33


def test_education_compares_level_subject_and_grade(client, discover):
    discover(advert(1, description="Python. A degree in Computer Science with a 2:1 or above."), advert(2, description="Python. A PhD in Physics is required."),
             advert(3, description="Python. A master's degree or equivalent experience."))
    history = [{"institution": "U", "level": "bachelor", "subject": "History", "grade": "2:1"}]
    save(client)
    assert part(match(client), "education")["score"] == 100
    assert part(match(client, "greenhouse:acme:2"), "education")["score"] == 20
    assert part(match(client, "greenhouse:acme:3"), "education")["score"] == 50
    save(client, education=history)
    assert part(match(client), "education")["score"] == 50
    save(client, education=[{**PROFILE["education"][0], "grade": "2:2"}])
    assert part(match(client), "education")["score"] == 40
    save(client, education=[])
    assert part(match(client), "education")["score"] is None


def test_refusals_and_large_experience_gaps_cap_the_score(client, discover):
    discover(advert(1, "Junior Developer", description="Python. We cannot sponsor visas."), advert(2, "Developer", description="Python. At least 5 years of experience."),
             need_sponsorship=False, max_years=9)
    save(client, needs_sponsorship=True)
    assert match(client)["score"] == 20 and "not available" in match(client)["blockers"][0]
    assert match(client, "greenhouse:acme:2")["score"] <= 20
    save(client, needs_sponsorship=False)
    assert match(client)["score"] > 20 and match(client)["blockers"] == []


def test_too_little_information_gives_no_number(client, discover):
    discover(advert(1, "Developer", description="A great team."))
    save(client, target_titles=[])
    assert match(client)["score"] is None


def test_jobs_are_ranked_by_match(client, discover):
    discover(advert(1, "Chef", description="Rust and Scala."), advert(2, "Junior Developer", description="Python and Docker."))
    save(client)
    assert titles(client, sort="match") == ["Junior Developer", "Chef"]


def test_wording_is_ranked_only_among_enough_adverts(client, discover):
    text = "We build payment APIs with Python and Docker for online shops. "
    discover(advert(1, description=text))
    save(client, summary="I build APIs for online shops and payment systems with Python and Docker containers.")
    assert part(match(client), "wording")["score"] is None
    discover(advert(1, description=text), *[advert(number, f"Role {number}", description=f"Gardening and catering number {number}. Python.") for number in range(2, 26)])
    assert part(match(client), "wording")["score"] == 100


def test_skill_gaps_count_suitable_jobs_only(client, discover):
    discover(advert(1, "Junior Developer", description="Experience with Python and Rust."), advert(2, "Junior Engineer", description="Experience with Python, Rust and PostgreSQL."),
             advert(3, "Head Chef", description="Experience with Scala, Perl, PHP and Ruby."))
    save(client)
    data = client.get("/api/skills/gaps").json()
    assert data["considered"] == 2
    assert [(item["skill"], item["required"]) for item in data["gaps"]] == [("Rust", 2), ("PostgreSQL", 1)]
    assert "already know MySQL" in data["gaps"][1]["reason"]
    assert data["strengths"][0] == {"skill": "Python", "jobs": 2, "shown": True}


def test_right_to_work_wording_is_shown_without_deciding_the_label(client, discover):
    discover(advert(1, description="Python. You must have the right to work in the UK."))
    detail = client.get(f"/api/jobs/{UID}").json()["sponsorship_detail"]
    assert detail["status"] == "unclear" and detail["right_to_work"] == "You must have the right to work in the UK."
