import pytest

from backend.services.requirements import read_requirements

ADVERT = """We are a fintech.
Technologies we use
React, Kafka and Java
What you'll do
Build and look after services that customers depend on every day.
What we require
Proficiency with languages such as Java, Python, C++, or similar.
Experience with SQL. Docker is a plus.
A degree in Computer Science or a related field, or equivalent experience.
Must be graduating in 2027 or before.
Desirable
AWS
Benefits
Learn Kubernetes with a training budget. Great communication."""


def asked(text, title="Engineer", extra=()):
    return {(item.level, *item.skills) for item in read_requirements(title, text, extra).skills}


def test_an_advert_is_split_by_importance_and_choices_stay_together():
    assert asked(ADVERT) == {("required", "C++", "Java", "Python"), ("required", "SQL"), ("optional", "Docker"), ("optional", "AWS"),
                             ("mentioned", "React"), ("mentioned", "Kafka"), ("mentioned", "Kubernetes")}


def test_other_facts_are_found():
    result = read_requirements("Engineer", ADVERT)
    assert result.separated and result.graduation == "Must be graduating in 2027 or before."
    assert (result.degree.level, result.degree.fields, result.degree.open_field, result.degree.or_experience) == ("bachelor", ("computing",), True, True)
    assert result.duties == ("Build and look after services that customers depend on every day.",)
    assert result.soft_skills == ()  # praise in the benefits section is not a requirement


@pytest.mark.parametrize("text, expected", [
    ("Python and SQL.", {("required", "Python"), ("required", "SQL")}),  # nothing is marked, so all of it counts
    ("Experience with Python and Docker.", {("required", "Python"), ("required", "Docker")}),
    ("You have used typed languages (Go, Java, C, Scala etc.).", {("required", "C", "Go", "Java", "Scala")}),
    ("Strong scripting with Python, TCL, Perl or Shell.", {("required", "Perl", "Python")}),
    ("Strong Python, plus experience with a cloud such as AWS or Azure.", {("required", "Python"), ("required", "AWS", "Azure")}),
    ("Strong Python. Experience with Python, Java or similar.", {("required", "Python")}),  # the firm demand wins
    ("Skills: Python, SQL\nBonus: Docker", {("required", "Python"), ("required", "SQL"), ("optional", "Docker")}),
    ("Experience with COBOL.", {("required", "COBOL")}),
])
def test_wording(text, expected):
    assert asked(text, extra=("COBOL",)) == expected


@pytest.mark.parametrize("text, level", [
    ("Bachelor's degree or equivalent practical experience.", "bachelor"), ("BSc/MSc/PhD in Physics", "bachelor"), ("A PhD in chemistry is required.", "doctorate"),
    ("HNC or HND in electronics", "foundation"), ("Comfortable with a high degree of autonomy.", None),
    ("We do not ask for formal qualifications or degree requirements.", None), ("A master's degree is a plus.", None),
])
def test_degrees(text, level):
    degree = read_requirements("Engineer", text).degree
    assert (degree and degree.level) == level
