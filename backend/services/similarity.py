"""How close the wording of each advert is to the profile, compared with the other adverts.

This is TF-IDF cosine similarity in plain Python. The raw number means little on
its own, so it is turned into a rank: "closer than 80% of the adverts found".
"""

from __future__ import annotations

import math
import re
import threading
from collections import Counter

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..models import CandidateProfile, Job

MIN_ADVERTS = 20  # a rank among a handful of adverts says nothing
MAX_ADVERTS = 2000  # the newest ones, which keeps the calculation to a second or two
WORD = re.compile(r"[a-z][a-z+#]{2,}")
_cache: dict = {}
_lock = threading.Lock()


def words(text: str) -> list:
    return [word[:-1] if word.endswith("s") and not word.endswith("ss") else word for word in WORD.findall(text.lower())]


def profile_text(profile: CandidateProfile) -> str:
    parts = [profile.summary, *profile.skills, *profile.target_titles, *profile.certifications]
    parts += [f"{item.subject} {item.details}" for item in profile.education]
    parts += [f"{item.title} {item.description} {' '.join(item.skills)}" for item in profile.employment]
    parts += [f"{item.name} {item.description} {' '.join(item.skills)}" for item in profile.projects]
    return "\n".join(part for part in parts if part)


def ranks(session: Session, profile: CandidateProfile) -> dict:
    """Map each job's uid to the share of other adverts it beats, from 0 to 1."""
    size = session.execute(select(func.count(), func.sum(func.length(Job.description)))).one()
    key = (id(session.get_bind()), profile_text(profile), *size)
    with _lock:
        if _cache.get("key") != key:
            _cache.update(key=key, ranks=_rank(session, profile))
        return _cache["ranks"]


def _rank(session: Session, profile: CandidateProfile) -> dict:
    wanted = Counter(words(profile_text(profile)))
    rows = session.execute(select(Job.uid, Job.title, Job.description).where(func.length(Job.description) > 0)
                           .order_by(Job.first_seen.desc()).limit(MAX_ADVERTS)).all()
    if len(rows) < MIN_ADVERTS or len(wanted) < 10:
        return {}
    adverts, seen_in = {}, Counter()
    for uid, title, description in rows:
        counts = Counter(words(f"{title}\n{description}"))
        seen_in.update(counts.keys())
        adverts[uid] = counts
    rarity = {word: math.log(len(rows) / count) for word, count in seen_in.items()}
    weight = {word: (1 + math.log(count)) * rarity[word] for word, count in wanted.items() if word in rarity}
    scores = {}
    for uid, counts in adverts.items():
        length = math.sqrt(sum(((1 + math.log(count)) * rarity[word]) ** 2 for word, count in counts.items())) or 1
        shared = counts.keys() & weight.keys()
        scores[uid] = sum(weight[word] * (1 + math.log(counts[word])) * rarity[word] for word in shared) / length
    ordered = sorted(scores.values())
    below = {score: place for place, score in reversed(list(enumerate(ordered)))}
    return {uid: below[score] / (len(ordered) - 1) for uid, score in scores.items()}
