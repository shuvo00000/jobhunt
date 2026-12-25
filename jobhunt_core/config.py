"""Settings, read from .env or the environment, and where files live."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

DEFAULT_SEARCH_TERMS = [
    "graduate software engineer", "junior software engineer",
    "junior python developer", "graduate developer",
]
DEFAULT_TITLE_EXCLUSIONS = [
    "senior", "sr", "lead", "principal", "staff", "head of", "manager", "architect",
    "director", "contract", "sales", "recruiter",
]
DEFAULT_BODY_EXCLUSIONS = [
    "security clearance", "sc clearance", "dv clearance", "sc cleared", "dv cleared",
    "security cleared", "must be sc",
]
DEFAULT_BOARD_TITLES = ["software", "engineer", "developer", "data", "graduate", "junior"]


@dataclass
class Settings:
    terms: list = field(default_factory=lambda: list(DEFAULT_SEARCH_TERMS))
    location: str = "London"
    distance: int = 25
    max_days: int = 7
    max_years: int = 4
    need_sponsorship: bool = True
    follow_up_days: int = 14
    title_exclusions: list = field(default_factory=lambda: list(DEFAULT_TITLE_EXCLUSIONS))
    body_exclusions: list = field(default_factory=lambda: list(DEFAULT_BODY_EXCLUSIONS))
    greenhouse_boards: list = field(default_factory=list)
    lever_sites: list = field(default_factory=list)
    sources: list = field(default_factory=list)  # empty means every source that is set up
    board_titles: list = field(default_factory=lambda: list(DEFAULT_BOARD_TITLES))
    board_locations: list = field(default_factory=lambda: ["London", "United Kingdom", "UK"])


def load_env(path: Path) -> None:
    """Read a .env file. Real environment variables win over the file."""
    if not path.exists():
        return
    # utf-8-sig also copes with the invisible marker some Windows editors add.
    for raw in path.read_text(encoding="utf-8-sig").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


def env(name: str, default: str = "") -> str:
    """Like os.environ.get, but a blank value counts as not set."""
    return os.environ.get(name, "").strip() or default


def env_list(name: str, default: list) -> list:
    items = [item.strip() for item in env(name).split(",") if item.strip()]
    return items or list(default)


def env_int(name: str, default: int) -> int:
    value = env(name, str(default))
    try:
        return int(value)
    except ValueError:
        raise ValueError(f"{name} in .env must be a whole number, not '{value}'") from None


def load_settings() -> Settings:
    location = env("LOCATION", "London")
    return Settings(
        terms=env_list("SEARCH_TERMS", DEFAULT_SEARCH_TERMS),
        location=location,
        distance=env_int("DISTANCE_MILES", 25),
        max_days=env_int("MAX_DAYS_OLD", 7),
        max_years=env_int("MAX_YEARS_EXPERIENCE", 4),
        need_sponsorship=env("NEED_SPONSORSHIP", "yes").lower() in {"yes", "true", "1", "y"},
        follow_up_days=env_int("FOLLOW_UP_DAYS", 14),
        title_exclusions=env_list("TITLE_MUST_NOT_CONTAIN", DEFAULT_TITLE_EXCLUSIONS),
        body_exclusions=env_list("BODY_MUST_NOT_CONTAIN", DEFAULT_BODY_EXCLUSIONS),
        greenhouse_boards=env_list("GREENHOUSE_BOARDS", []),
        lever_sites=env_list("LEVER_SITES", []),
        board_titles=env_list("BOARD_TITLES", DEFAULT_BOARD_TITLES),
        board_locations=env_list("BOARD_LOCATIONS", [location, "United Kingdom", "UK"]),
    )
