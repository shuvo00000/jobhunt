#!/usr/bin/env python3
"""Finds UK graduate software jobs, checks visa sponsorship, and tracks your applications.

Run it with no options for the daily search. It never applies to a job, and it
only sends email when you pass --email.
"""

from __future__ import annotations

import argparse
import sys
import time
from datetime import datetime

from jobhunt_core import ai, digest, register, rules, sources, storage
from jobhunt_core.config import ROOT, Settings, load_env, load_settings
from jobhunt_core.net import RequestFailed

DB_PATH = ROOT / "jobs.db"
DIGEST_DIR = ROOT / "digests"
LETTER_DIR = ROOT / "cover_letters"
PROFILE_PATH = ROOT / "profile.md"
REGISTER_PATH = ROOT / "data" / "sponsor_register.csv"


def sort_jobs(conn, jobs: list, settings: Settings, sponsor_register, problems: list, live: bool) -> tuple:
    """Label each job, hide the clear mismatches, and save every one. Returns (kept, hidden)."""
    kept = hidden = 0
    for job in jobs:
        rules.label_sponsorship(job)
        reason = rules.reason_to_hide(job, settings)
        if not reason and live and job["source"] == "reed":
            # Only fetch the full advert for jobs that survived the quick check.
            try:
                sources.add_full_text(job)
                rules.label_sponsorship(job)
                reason = rules.reason_to_hide(job, settings)
                time.sleep(0.2)
            except RequestFailed as error:
                problems.append(f"Reed details for {job['title']}: {error}")
        register.label_licence(job, sponsor_register)
        if reason:
            job.update(status="filtered", verdict=reason)
            hidden += 1
        else:
            kept += 1
        storage.save(conn, job)
    return kept, hidden


def score_jobs(conn, limit: int, problems: list) -> None:
    if not ai.available():
        print("scoring skipped: no ANTHROPIC_API_KEY in .env")
        return
    if not PROFILE_PATH.exists():
        print("scoring skipped: copy profile.example.md to profile.md and fill it in first")
        return
    profile, done = PROFILE_PATH.read_text(encoding="utf-8-sig"), 0
    for job in storage.waiting_for_score(conn, limit):
        try:
            storage.save_score(conn, job["uid"], ai.score(job, profile))  # saved one by one, so a crash loses nothing
            done += 1
        except ai.CannotUseAI as error:
            problems.append(f"Scoring stopped: {error}")
            break
        except RequestFailed as error:
            print(f"  {job['title']}: {error}")
    print(f"{done} scored")


def run_search(conn, args) -> None:
    settings, problems = load_settings(), []
    if args.email:
        digest.check_email_settings()  # find out now, not after the whole search
    print("searching")
    found, source_problems = sources.fetch_all(settings)
    problems += source_problems
    if settings.need_sponsorship:
        problem = register.refresh(REGISTER_PATH)
        problems += [problem] if problem else []
    fresh, repeats = storage.only_new(conn, found)
    print(f"{len(found)} found, {len(fresh)} new, {repeats} repeated on another board")
    kept, hidden = sort_jobs(conn, fresh, settings, register.Register.load(REGISTER_PATH), problems, live=True)
    print(f"{kept} kept, {hidden} hidden")
    if not args.no_llm:
        score_jobs(conn, args.limit, problems)
    today = datetime.now().strftime("%Y-%m-%d")
    follow_ups = storage.to_follow_up(conn, settings.follow_up_days)
    path = digest.write(DIGEST_DIR / f"{today}.md", storage.seen_on(conn, today), follow_ups, problems,
                        settings.need_sponsorship)
    print(f"wrote {path}")
    for problem in problems:
        print(f"warning: {problem}", file=sys.stderr)
    if args.email and (kept or follow_ups or problems):
        digest.send(path)
        print("emailed the digest")
    elif args.email:
        print("nothing new, so no email was sent")


def run_demo() -> None:
    """Use the sample adverts and a throwaway database. Your real data is not touched."""
    conn = storage.connect(":memory:")
    sample_register = register.Register(["Northbank Technology Limited", "Halyard Analytics Ltd", "Mealwise Foods Ltd"])
    jobs, _ = storage.only_new(conn, sources.load_demo(ROOT / "sample_jobs.json"))
    kept, hidden = sort_jobs(conn, jobs, Settings(), sample_register, [], live=False)
    path = digest.write(DIGEST_DIR / "demo.md", storage.seen_on(conn, datetime.now().strftime("%Y-%m-%d")), [], [], True)
    conn.close()
    print(f"{len(jobs)} sample adverts: {kept} kept, {hidden} hidden\nwrote {path}")


def show_list(conn, status: str) -> None:
    if status not in storage.STATUSES:
        raise ValueError(f"status must be one of: {', '.join(storage.STATUSES)}")
    jobs = storage.with_status(conn, status)
    for job in jobs:
        score = f"{job['score']}/10" if job["score"] else "-"
        print(f"{score:>5}  {job['title'][:45]:45}  {(job['company'] or '')[:25]:25}  {job['uid']}")
        if status == "filtered":
            print(f"       {job['verdict']}")
    print(f"{len(jobs)} with status '{status}'")


def show_job(conn, uid: str) -> None:
    job = storage.find(conn, uid)
    print("\n".join(digest.job_lines(job, need_sponsorship=bool(job["sponsorship"]))))
    print(f"Status: {job['status']}")
    for event in storage.history_of(conn, job["uid"]):
        print(f"  {event['at'][:10]}  {event['status']}")
    if job["notes"]:
        print(f"Notes:\n{job['notes']}")
    print(f"\n{job['description']}")


def show_report(conn, settings: Settings) -> None:
    data = storage.report(conn)
    print("Jobs by status")
    for status in storage.STATUSES:
        print(f"  {status:10} {data['counts'].get(status, 0)}")
    applied, interviews = data["reached"].get("applied", 0), data["reached"].get("interview", 0)
    if applied:
        print(f"\n{applied} applications, {interviews} reached interview ({interviews / applied:.0%})")
        for row in data["by_source"]:
            print(f"  {row['source']:10} {row['applied']} applied, {row['interviews']} interviews")
    waiting = storage.to_follow_up(conn, settings.follow_up_days)
    if waiting:
        print(f"\nNo reply after {settings.follow_up_days} days")
        for job in waiting:
            print(f"  {job['applied_at'][:10]}  {job['title']} at {job['company']}  {job['uid']}")


def check_company(name: str) -> None:
    problem = register.refresh(REGISTER_PATH)
    if problem:
        print(f"warning: {problem}", file=sys.stderr)
    sponsor_register = register.Register.load(REGISTER_PATH)
    if not sponsor_register:
        raise RuntimeError("the sponsor register could not be downloaded")
    status, names = sponsor_register.check(name)
    print(f"{name}: {status}" + (f" ({names})" if names else ""))


def draft_letter(conn, uid: str) -> None:
    if not ai.available():
        raise ValueError("ANTHROPIC_API_KEY is needed to draft a cover letter")
    if not PROFILE_PATH.exists():
        raise ValueError("copy profile.example.md to profile.md and fill it in first")
    job = storage.find(conn, uid)
    letter = ai.cover_letter(job, PROFILE_PATH.read_text(encoding="utf-8-sig"))
    print(f"wrote {digest.save_letter(LETTER_DIR, job, letter)}\nCheck every claim in it before you send it.")


def parse_args(argv=None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    search = parser.add_argument_group("searching")
    search.add_argument("--demo", action="store_true", help="try it on sample adverts, no keys needed")
    search.add_argument("--no-llm", action="store_true", help="skip AI scoring")
    search.add_argument("--limit", type=int, default=20, help="most jobs to score in one run (default 20)")
    search.add_argument("--email", action="store_true", help="email the digest")
    track = parser.add_argument_group("tracking (UID can be any part that is unique)")
    track.add_argument("--list", metavar="STATUS", nargs="?", const="new", help="list jobs, 'new' if you give no status")
    track.add_argument("--show", metavar="UID", help="show one job in full")
    track.add_argument("--applied", metavar="UID", help="mark a job as applied")
    track.add_argument("--set-status", nargs=2, metavar=("UID", "STATUS"), help=", ".join(storage.STATUSES))
    track.add_argument("--note", nargs=2, metavar=("UID", "TEXT"), help="add a dated note to a job")
    track.add_argument("--report", action="store_true", help="totals, interview rate and overdue replies")
    extra = parser.add_argument_group("extras")
    extra.add_argument("--check-company", metavar="NAME", help="look an employer up on the sponsor register")
    extra.add_argument("--draft", metavar="UID", help="draft a cover letter with AI")
    return parser.parse_args(argv)


def main(argv=None) -> int:
    # Scheduled runs on Windows log in an old encoding that cannot print every
    # character in a job title. Replace those rather than crash.
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="replace")
    args, conn = parse_args(argv), None
    try:
        load_env(ROOT / ".env")
        if args.demo:
            run_demo()
            return 0
        if args.check_company:
            check_company(args.check_company)
            return 0
        conn = storage.connect(DB_PATH)
        if args.applied or args.set_status:
            uid, status = args.set_status or (args.applied, "applied")
            job = storage.set_status(conn, uid, status)
            print(f"{job['title']} at {job['company']}: {status}")
        elif args.note:
            job = storage.add_note(conn, *args.note)
            print(f"note added to {job['title']} at {job['company']}")
        elif args.list:
            show_list(conn, args.list)
        elif args.show:
            show_job(conn, args.show)
        elif args.report:
            show_report(conn, load_settings())
        elif args.draft:
            draft_letter(conn, args.draft)
        else:
            run_search(conn, args)
        return 0
    except (ValueError, RuntimeError, RequestFailed, ai.CannotUseAI) as error:
        print(f"error: {error}", file=sys.stderr)
        return 2
    finally:
        if conn:
            conn.close()


if __name__ == "__main__":
    raise SystemExit(main())
