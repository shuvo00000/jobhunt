import pytest

from backend.services.enrich import level, salary_in_advert, salary_range, work_mode
from backend.services.skills import canonical, skills_in


@pytest.mark.parametrize("text, expected", [
    ("Python, Go, and C++.", {"Python", "Go", "C++"}),
    ("Go above and beyond. C-level support. Spring 2027 start.", set()),
    ("C/C++ on Linux", {"C", "C++", "Linux"}),
    ("C# and .NET Core", {"C#", ".NET"}),
    ("R&D team using R, Python", {"R", "Python"}),
    ("Our research and development (R&D)", set()),
    ("TypeScript/React with Node.js and PostgreSQL", {"TypeScript", "React", "Node.js", "PostgreSQL"}),
    ("NoSQL stores", set()),
])
def test_skills(text, expected):
    assert skills_in(text) == expected


def test_skill_names_are_tidied():
    assert [canonical(name) for name in ("postgres", "javascript", " k8s ", "Fortran 90")] == ["PostgreSQL", "JavaScript", "Kubernetes", "Fortran 90"]


@pytest.mark.parametrize("title, text, expected", [
    ("Graduate Engineer", "", "graduate"), ("Software Engineer", "Our recent graduates love it", "graduate"),
    ("Senior Engineer", "Mentor recent graduates", "senior"), ("Internal Tools Engineer", "", ""), ("Software Intern", "", "internship"),
])
def test_level(title, text, expected):
    assert level(title, text) == expected


@pytest.mark.parametrize("location, text, expected", [
    ("Remote, UK", "", "remote"), ("London", "Hybrid working, 2 days", "hybrid"), ("London", "Hybrid cloud platforms", ""),
    ("London", "This is an office-based role", "onsite"), ("London", "Support remote teams", ""),
])
def test_work_mode(location, text, expected):
    assert work_mode("Engineer", location, text) == expected


def test_day_rates_are_not_yearly_salaries():
    assert salary_range("£300 to £400") == (None, None)
    assert salary_range("£30,000 to £35,000") == (30000, 35000)


@pytest.mark.parametrize("text, expected", [
    ("Compensation: £85,000 - £110,000 + benefits", "£85,000 to £110,000 (from the advert text)"),
    ("£30k-£35k", "£30,000 to £35,000 (from the advert text)"),
    ("£32,500 to £38,250", "£32,500 to £38,250 (from the advert text)"),
    ("Learning budget of £1,000 a year", ""), ("We raised £500m", ""), ("A bonus of £10,000", ""), ("£300 - £400 a day", ""),
])
def test_salary_ranges_are_read_from_the_advert(text, expected):
    assert salary_in_advert(text) == expected
