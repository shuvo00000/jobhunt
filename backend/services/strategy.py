"""What your applications so far say, and what to do next.

Everything is counted from the database. A comparison is only made when each side
has enough applications, because three of anything proves nothing.
"""

from __future__ import annotations

from collections import Counter
from datetime import date, datetime, timedelta
from statistics import median

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import Approval, InterviewSession, Job, history
from . import dashboard, gaps, interviews
from .applications import SUBMITTED, applied_dates
from .matching import Matcher

ENOUGH = 5  # applications in a group before its rate means anything
REPLIES = ("assessment", "interview", "offer", "rejected")
CLEAR_GAP = 0.2


def outcomes(session: Session, matcher: Matcher) -> dict:
    """The funnel, reply times, and how different kinds of applications did."""
    sent = applied_dates(session)
    jobs = {job.uid: job for job in session.scalars(select(Job).where(Job.uid.in_(sent)))}
    reached: dict = {uid: {jobs[uid].status} for uid in jobs}
    first_reply: dict = {}
    for uid, status, at in session.execute(select(history.c.uid, history.c.status, history.c.at).order_by(history.c.at)):
        if uid in jobs:
            reached[uid].add(status)
            if status in REPLIES:
                first_reply.setdefault(uid, at[:10])
    # A job moved back to an earlier stage was not really applied for.
    counted = [uid for uid in jobs if reached[uid] & set(SUBMITTED) and jobs[uid].status not in ("new", "shortlisted", "preparing", "archived", "filtered")]
    replied = {uid for uid in counted if reached[uid] & set(REPLIES)}
    interviewed = {uid for uid in counted if reached[uid] & {"interview", "offer"}}
    offered = {uid for uid in counted if "offer" in reached[uid]}
    days = [(date.fromisoformat(first_reply[uid]) - date.fromisoformat(sent[uid])).days for uid in replied if uid in first_reply]
    scores = {uid: (matcher.match(jobs[uid]) or {}).get("score") for uid in counted}

    def group(title: str, name_of) -> dict:
        totals, good = Counter(), Counter()
        for uid in counted:
            if name := name_of(jobs[uid]):
                totals[name] += 1
                good[name] += uid in interviewed
        return {"title": title, "rows": [{"name": name, "applications": number, "interviews": good[name], "enough": number >= ENOUGH} for name, number in totals.most_common()]}

    return {
        "applications": len(counted), "replies": len(replied), "interviews": len(interviewed), "offers": len(offered),
        "waiting": sum(jobs[uid].status == "applied" for uid in counted), "reply_days": round(median(days)) if (days := [day for day in days if day >= 0]) else None,
        "groups": [
            group("Match score", lambda job: None if scores[job.uid] is None else "70 or more" if scores[job.uid] >= 70 else "50 to 69" if scores[job.uid] >= 50 else "Under 50"),
            group("Source", lambda job: job.source), group("Sponsorship wording", lambda job: {"offers": "Offered", "refuses": "Refused", "doubtful": "Doubtful", "unclear": "Not mentioned"}.get(job.sponsorship or "")),
            group("Level", lambda job: (job.level or "not stated").capitalize())],
        "last_two_weeks": sum(sent[uid] >= (date.today() - timedelta(days=14)).isoformat() for uid in counted),
    }


def practice(session: Session) -> dict:
    """How the practice interviews of the last two months went."""
    since = (datetime.now() - timedelta(days=60)).isoformat()
    questions = [item for row in session.scalars(select(InterviewSession).where(InterviewSession.created_at >= since)) for item in row.questions]
    return interviews.summarise(questions)


def priorities(session: Session, matcher: Matcher) -> list:
    """Up to six things to do this week, the most pressing first. Each says why."""
    found = []

    def add(title: str, reason: str, link: str, weight: int) -> None:
        found.append({"title": title, "reason": reason, "link": link, "weight": weight})

    data, results = dashboard.build(session), outcomes(session, matcher)
    metrics = data["metrics"]
    if not matcher.ready:
        add("Fill in your profile", "Matching, documents and interview practice all start from it.", "/profile", 100)
    if interviews_soon := [item for item in data["upcoming"] if item["kind"] == "interview"]:
        first = interviews_soon[0]
        add(f"Practise for your interview: {first['title']}", f"It is on {first['date'][:10]}.", f"/interviews?job={first['uid']}", 95)
    late = [item for item in data["attention"] if item["kind"] in ("deadline", "follow-up")]
    if late:
        add(f"Deal with {len(late)} overdue {'item' if len(late) == 1 else 'items'}", f"The oldest is {late[0]['title']}: {late[0]['text']}.", "/", 90)
    soon = [item for item in data["upcoming"] if item["kind"] == "deadline"]
    if soon:
        add(f"Finish the application for {soon[0]['title']}", f"The deadline is {soon[0]['date']}.", "/applications", 85)
    silent = [item for item in data["attention"] if item["kind"] == "no reply"]
    if silent:
        add(f"Follow up on {len(silent)} silent {'application' if len(silent) == 1 else 'applications'}", f"{silent[0]['title']} has been waiting the longest.", "/applications", 80)
    if waiting := session.scalars(select(Approval.id).where(Approval.status == "pending")).all():
        add(f"Answer {len(waiting)} {'question' if len(waiting) == 1 else 'questions'} from the agents", "They wait until you say yes or no.", "/automation", 70)
    unsent = metrics["shortlisted"] + metrics["preparing"]
    if unsent >= 3 or (unsent and not results["last_two_weeks"]):
        add("Send what you have already shortlisted", f"{unsent} {'application is' if unsent == 1 else 'applications are'} prepared or shortlisted and not sent.", "/applications", 65)
    elif not unsent and metrics["new"]:
        add("Shortlist two or three new jobs", f"{metrics['new']} new jobs are waiting to be looked at.", "/recommended", 60)
    elif not metrics["discovered"]:
        add("Run your first search", "There are no jobs to work with yet.", "/jobs", 92)
    found += [{**item, "weight": 55} for item in advice(results, practice(session))[:2]]
    if matcher.ready and (missing := gaps.find_gaps(session, matcher)["gaps"]):
        add(f"Spend some time on {missing[0]['skill']}", missing[0]["reason"], "/skills", 40)
    return sorted(found, key=lambda item: -item["weight"])[:6]


def advice(results: dict, practised: dict) -> list:
    """What the numbers suggest, and how sure that is."""
    found = []
    sent, replies, interviewed, offers = (results[name] for name in ("applications", "replies", "interviews", "offers"))
    settled = sent - results["waiting"]
    if sent < ENOUGH:
        return [{"title": "Keep sending applications", "reason": f"{sent} sent so far. Patterns become visible after about ten.", "link": "/recommended"}] if sent else []
    if sent >= 10 and replies / sent < 0.15:
        found.append({"title": "Work on your CV before you send more", "reason": f"{replies} of {sent} applications had any reply. That usually means the CV or the choice of jobs, not you.", "link": "/documents"})
    if settled >= 8 and replies and interviewed / replies < 0.25:
        found.append({"title": "Aim at closer matches", "reason": f"{interviewed} of {replies} replies led to an interview.", "link": "/recommended"})
    if interviewed >= 3 and not offers:
        found.append({"title": "Practise interviews", "reason": f"{interviewed} interviews and no offer yet. Your applications work, so the interview is the place to improve.", "link": "/interviews"})
    for group in results["groups"][:2]:  # by match score and by source, which you can act on
        rows = [(row["interviews"] / row["applications"], row) for row in group["rows"] if row["enough"]]
        if len(rows) > 1:
            (low, worst), (high, best) = min(rows, key=lambda item: item[0]), max(rows, key=lambda item: item[0])
            if high - low >= CLEAR_GAP:
                found.append({"title": f"{group['title']}: do more with \"{best['name']}\"", "link": "/recommended",
                              "reason": f"{best['interviews']} of {best['applications']} led to an interview, against {worst['interviews']} of {worst['applications']} for \"{worst['name']}\"."})
    weak = [(score, kind) for kind, score in practised["by_kind"].items() if score < 3 and practised["counts"][kind] >= 3]
    if weak:
        found.append({"title": f"Practise {min(weak)[1]} questions", "reason": f"Your average in practice is {min(weak)[0]} out of 5.", "link": "/interviews"})
    return found
