"""Starting workflows at set times, whether or not a browser is open.

The times are in the database and are looked at twice a minute. A run that was
missed because the computer was off is done once, soon after JobHunt starts.
"""

from __future__ import annotations

import logging
import sqlite3
from datetime import datetime

from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger
from apscheduler.triggers.interval import IntervalTrigger
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import Schedule, Setting
from ..services import backup
from .orchestrator import NotPossible, Orchestrator

log = logging.getLogger("jobhunt.scheduler")
DAYS = {"daily": "*", "weekdays": "mon-fri", "weekly": "mon"}


def next_time(schedule: Schedule, after: datetime | None = None) -> str:
    """The next time it should run, in local time. APScheduler handles the clock changes."""
    start = (after or datetime.now()).astimezone()
    if schedule.repeat == "hours":
        trigger = IntervalTrigger(hours=schedule.every_hours, start_date=start)
        found = trigger.get_next_fire_time(start, start)
    else:
        hour, minute = schedule.at.split(":")
        found = CronTrigger(day_of_week=DAYS[schedule.repeat], hour=int(hour), minute=int(minute)).get_next_fire_time(None, start)
    return found.replace(tzinfo=None, microsecond=0).isoformat()


def is_paused(session: Session) -> bool:
    setting = session.get(Setting, "automation")
    return bool(setting and setting.value.get("paused"))


def set_paused(session: Session, paused: bool) -> None:
    session.merge(Setting(key="automation", value={"paused": paused}))


def task_for(schedule: Schedule) -> dict:
    return {**schedule.options, "search_id": schedule.search_id} if schedule.workflow == "daily" else {}


class Scheduler:
    def __init__(self, orchestrator: Orchestrator):
        self.orchestrator = orchestrator
        self._clock = BackgroundScheduler(daemon=True)

    def start(self) -> None:
        self._clock.add_job(self.tick, "interval", seconds=30, max_instances=1, coalesce=True, next_run_time=datetime.now().astimezone())
        self._clock.start()

    def stop(self) -> None:
        if self._clock.running:
            self._clock.shutdown(wait=False)

    def _daily_backup(self) -> None:
        try:
            backup.daily(self.orchestrator.database)
        except (OSError, sqlite3.Error):  # a full disk, for example, must not stop the schedules
            log.exception("the daily backup did not work")

    def tick(self, at: datetime | None = None) -> int:
        """Queue everything that is due. Returns how many were started."""
        moment, started = at or datetime.now(), 0
        self._daily_backup()
        with self.orchestrator.database.session() as session:
            if is_paused(session):
                return 0
            due = select(Schedule).where(Schedule.enabled, Schedule.next_run_at <= moment.isoformat(timespec="seconds"))
            for schedule in session.scalars(due).all():
                schedule.next_run_at = next_time(schedule, moment)  # first, so that a problem cannot make it repeat at once
                try:
                    self.orchestrator.queue(session, schedule.workflow, task_for(schedule), "schedule", schedule.name, schedule.id)
                    schedule.last_run_at = moment.isoformat(timespec="seconds")
                    started += 1
                except NotPossible:
                    log.info("schedule %s skipped, its last run has not finished", schedule.name)
                session.commit()
        return started
