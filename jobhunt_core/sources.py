"""Fetching adverts. Every source returns the same shape of dictionary.

`full_text` is False when the board only gave us the start of the advert. That
matters: a rule that finds nothing in half an advert has not proved anything.
"""

from __future__ import annotations

import base64
import json
import re
import urllib.parse
from datetime import datetime, timedelta
from pathlib import Path

from .config import Settings, env
from .net import RequestFailed, request_json
from .text import iso_date, strip_html

MAX_PAGES = 2
MAX_ADVERT = 100_000  # characters. Real adverts are far shorter


def make_job(source: str, ident, **fields) -> dict:
    job = {
        "uid": f"{source}:{ident}", "source": source.split(":")[0], "title": "", "company": "",
        "location": "", "url": "", "posted": "", "closes": "", "salary": "",
        "description": "", "full_text": True,
    }
    job.update({key: value for key, value in fields.items() if value is not None})
    for key in ("title", "company", "location"):
        job[key] = re.sub(r"\s+", " ", strip_html(job[key]))
    job["description"] = job["description"][:MAX_ADVERT]
    return job


def salary_text(low, high) -> str:
    amounts = sorted({int(amount) for amount in (low, high) if amount})
    return " to ".join(f"£{amount:,}" for amount in amounts)


def fetch_adzuna(term: str, settings: Settings) -> list:
    jobs = []
    for page in range(1, MAX_PAGES + 1):
        query = urllib.parse.urlencode({
            "app_id": env("ADZUNA_APP_ID"), "app_key": env("ADZUNA_APP_KEY"),
            "results_per_page": 50, "what": term, "where": settings.location,
            "distance": round(settings.distance * 1.60934),  # Adzuna wants kilometres
            "max_days_old": settings.max_days, "content-type": "application/json",
        })
        rows = request_json(f"https://api.adzuna.com/v1/api/jobs/gb/search/{page}?{query}").get("results") or []
        for row in rows:
            estimated = str(row.get("salary_is_predicted")) == "1"
            jobs.append(make_job(
                "adzuna", row.get("id"), title=row.get("title"),
                company=(row.get("company") or {}).get("display_name"),
                location=(row.get("location") or {}).get("display_name"),
                url=row.get("redirect_url"), posted=iso_date(row.get("created")),
                salary="" if estimated else salary_text(row.get("salary_min"), row.get("salary_max")),
                description=strip_html(row.get("description")), full_text=False,
            ))
        if len(rows) < 50:
            break
    return jobs


def _reed_headers() -> dict:
    token = base64.b64encode(f"{env('REED_API_KEY')}:".encode()).decode()
    return {"Authorization": f"Basic {token}"}


def fetch_reed(term: str, settings: Settings) -> list:
    jobs = []
    oldest = (datetime.now() - timedelta(days=settings.max_days)).strftime("%Y-%m-%d")
    for page in range(MAX_PAGES):
        query = urllib.parse.urlencode({
            "keywords": term, "locationName": settings.location,
            "distanceFromLocation": settings.distance, "resultsToTake": 100, "resultsToSkip": page * 100,
        })
        rows = request_json(f"https://www.reed.co.uk/api/1.0/search?{query}", _reed_headers()).get("results") or []
        for row in rows:
            job = make_job(
                "reed", row.get("jobId"), title=row.get("jobTitle"), company=row.get("employerName"),
                location=row.get("locationName"), url=row.get("jobUrl"), posted=iso_date(row.get("date")),
                closes=iso_date(row.get("expirationDate")),
                salary=salary_text(row.get("minimumSalary"), row.get("maximumSalary")),
                description=strip_html(row.get("jobDescription")), full_text=False,
            )
            # Reed's search has no date option, so apply MAX_DAYS_OLD here.
            if not job["posted"] or job["posted"] >= oldest:
                jobs.append(job)
        if len(rows) < 100:
            break
    return jobs


def add_full_text(job: dict) -> None:
    """Reed's search gives a short description. Its details page gives all of it."""
    if job["source"] != "reed" or job["full_text"]:
        return
    ident = job["uid"].split(":", 1)[1]
    details = request_json(f"https://www.reed.co.uk/api/1.0/jobs/{ident}", _reed_headers())
    description = strip_html(details.get("jobDescription"))
    if len(description) >= len(job["description"]):
        job.update(description=description, full_text=True)


def wanted_on_board(job: dict, settings: Settings) -> bool:
    """A company board lists every job it has, worldwide. Keep the relevant ones."""
    # Places match as whole words, or "UK" would let "Ukraine" through.
    in_place = not job["location"] or any(
        re.search(rf"\b{re.escape(place)}\b", job["location"], re.I) for place in settings.board_locations)
    # Titles match from the start of a word, so "engineer" also finds "Engineering".
    relevant = any(re.search(rf"\b{re.escape(word)}", job["title"], re.I) for word in settings.board_titles)
    return in_place and relevant


def fetch_greenhouse(board: str, settings: Settings) -> list:
    url = f"https://boards-api.greenhouse.io/v1/boards/{urllib.parse.quote(board)}/jobs?content=true"
    jobs = [make_job(
        f"greenhouse:{board}", row.get("id"), title=row.get("title"), company=row.get("company_name") or board,
        location=(row.get("location") or {}).get("name"), url=row.get("absolute_url"),
        # updated_at moves whenever the advert is edited, so it is not the posting date.
        posted=iso_date(row.get("first_published") or row.get("updated_at")),
        closes=iso_date(row.get("application_deadline")), description=strip_html(row.get("content")),
    ) for row in request_json(url).get("jobs") or []]
    return [job for job in jobs if wanted_on_board(job, settings)]


def fetch_lever(site: str, settings: Settings) -> list:
    url = f"https://api.lever.co/v0/postings/{urllib.parse.quote(site)}?mode=json"
    jobs = []
    for row in request_json(url) or []:
        # Requirements sit in "lists" and visa notes are often in "additional".
        parts = [row.get("description") or row.get("descriptionPlain")]
        parts += [f"<p>{part.get('text', '')}</p>{part.get('content', '')}" for part in row.get("lists") or []]
        parts.append(row.get("additional") or row.get("additionalPlain"))
        jobs.append(make_job(
            f"lever:{site}", row.get("id"), title=row.get("text"), company=site,
            location=(row.get("categories") or {}).get("location"), url=row.get("hostedUrl"),
            posted=iso_date(row.get("createdAt")),
            description=strip_html("<br>".join(part for part in parts if part)),
        ))
    return [job for job in jobs if wanted_on_board(job, settings)]


def load_demo(path: Path) -> list:
    rows = json.loads(path.read_text(encoding="utf-8"))
    return [{**make_job("demo", 0), **row} for row in rows]


def fetch_all(settings: Settings) -> tuple:
    """Return (jobs, problems). One broken source must not stop the others."""
    tasks = []

    def wanted(source: str) -> bool:
        return not settings.sources or source in settings.sources

    if wanted("adzuna") and env("ADZUNA_APP_ID") and env("ADZUNA_APP_KEY"):
        tasks += [(f"Adzuna '{term}'", fetch_adzuna, term) for term in settings.terms]
    if wanted("reed") and env("REED_API_KEY"):
        tasks += [(f"Reed '{term}'", fetch_reed, term) for term in settings.terms]
    tasks += [(f"Greenhouse {board}", fetch_greenhouse, board) for board in settings.greenhouse_boards if wanted("greenhouse")]
    tasks += [(f"Lever {site}", fetch_lever, site) for site in settings.lever_sites if wanted("lever")]
    if not tasks:
        raise ValueError("no job sources are set up. Add Adzuna or Reed keys to .env, or try --demo")

    jobs, problems = [], []
    for label, fetch, target in tasks:
        try:
            found = fetch(target, settings)
            print(f"  {label}: {len(found)}")
            jobs += found
        except RequestFailed as error:
            print(f"  {label}: FAILED, {error}")
            problems.append(f"{label}: {error}")
    if len(problems) == len(tasks):
        raise RuntimeError("every job source failed, so there is nothing to report")
    return jobs, problems
