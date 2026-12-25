"""Building the FastAPI application."""

from __future__ import annotations

import logging
import threading
import traceback
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import func, select
from sqlalchemy.exc import OperationalError
from starlette.middleware.trustedhost import TrustedHostMiddleware

from jobhunt_core.config import ROOT

from .agents.orchestrator import Orchestrator
from .agents.scheduler import Scheduler
from . import VERSION
from .db import Database
from .models import JobSearch, Schedule
from .routes import applications, assistant, automation, documents, interviews, jobs, system, workspace
from .security import LOCAL_HOSTS, LocalOnly
from .services import discovery
from .services.diagnostics import ErrorLog
from .services.enrich import enrich_pending
from .services.matching import read_ahead, warm
from .services.sponsorship import RegisterFile

log = logging.getLogger("jobhunt")
LOGGERS = ("jobhunt", "apscheduler")  # whose errors are remembered
FRONTEND = ROOT / "frontend" / "dist"


def create_app(database_path: Path, register_path: Path, frontend: Path = FRONTEND, background: bool = True) -> FastAPI:
    """`background` starts the agents' worker and the scheduler. Tests turn it off and do that work step by step."""
    @asynccontextmanager
    async def lifespan(app: FastAPI):
        for name in LOGGERS:
            logging.getLogger(name).addHandler(errors)
        backup = database.migrate()
        if backup:
            log.warning("database upgraded, the earlier version is saved at %s", backup)
        with database.session() as session:
            discovery.close_interrupted(session)
            if not session.scalar(select(func.count()).select_from(JobSearch)):
                session.add(discovery.default_search())
                session.commit()
            if not session.scalar(select(func.count()).select_from(Schedule)):
                session.add(automation.first_schedule(session))
                session.commit()
            enrich_pending(session)
            adverts = read_ahead(session)
        orchestrator.recover()
        if background:
            threading.Thread(target=warm, args=(adverts,), daemon=True).start()
            orchestrator.start()
            scheduler.start()
        yield
        scheduler.stop()
        orchestrator.stop()
        database.close()
        for name in LOGGERS:
            logging.getLogger(name).removeHandler(errors)

    database = Database(database_path)
    app = FastAPI(title="JobHunt", version=VERSION, lifespan=lifespan)
    register = RegisterFile(register_path)
    orchestrator = Orchestrator(database, register, (3, 15) if background else (0, 0))
    scheduler = Scheduler(orchestrator)
    app.state.database, app.state.register, app.state.orchestrator, app.state.scheduler = database, register, orchestrator, scheduler

    app.state.errors = errors = ErrorLog(database.path.parent / "data" / "errors.jsonl")

    app.add_middleware(TrustedHostMiddleware, allowed_hosts=LOCAL_HOSTS)
    app.add_middleware(LocalOnly)  # added last, so it is the first to see a request

    @app.exception_handler(OperationalError)
    async def database_busy(_request: Request, error: OperationalError):
        log.error("database error: %s", error)
        return JSONResponse({"detail": "The database is busy or unavailable. Try again in a moment."}, 503)

    @app.exception_handler(Exception)
    async def unexpected(request: Request, error: Exception):
        """The person sees a plain message. The details go to the error log, which Settings shows."""
        errors.add(f"{request.method} {request.url.path}", f"{type(error).__name__}: {error}", "".join(traceback.format_exception(error)))
        return JSONResponse({"detail": "Something went wrong in JobHunt. The details are in Settings, under Problems."}, 500)

    for module in (workspace, jobs, applications, documents, automation, interviews, assistant, system):
        app.include_router(module.router)
    _serve_frontend(app, frontend)
    return app


def _serve_frontend(app: FastAPI, folder: Path) -> None:
    """Serve the built interface, so everyday use needs one process."""
    if (folder / "assets").is_dir():
        app.mount("/assets", StaticFiles(directory=folder / "assets"))

    @app.get("/{path:path}", include_in_schema=False)
    def page(path: str):
        if path.startswith("api/"):
            return JSONResponse({"detail": "Not found"}, 404)
        if path == "favicon.svg" and (folder / path).is_file():
            return FileResponse(folder / path)
        if not (folder / "index.html").is_file():
            return JSONResponse({"detail": "The interface has not been built. Run: frontend\\npmw run build"}, 503)
        # Addresses such as /applications are handled by the interface itself.
        return FileResponse(folder / "index.html", headers={"Cache-Control": "no-cache"})
