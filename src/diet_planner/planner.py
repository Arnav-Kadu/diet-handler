"""Load the plan + settings and figure out where you are in the 4-week cycle."""
from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CONFIG = ROOT / "config"
PLAN_PATH = CONFIG / "plan.json"
SETTINGS_PATH = CONFIG / "settings.json"

IST = timezone(timedelta(hours=5, minutes=30))

DEFAULT_SETTINGS = {
    "name": "User",
    "start_date": "2026-06-15",      # should be a Monday
    "order_cadence_days": 3,
    "blinkit": {"phone": "", "location": "Nagpur", "address_hint": ""},
}


def today_ist() -> date:
    """Today in India time (CI runners are UTC)."""
    return datetime.now(IST).date()


def load_settings() -> dict:
    s = dict(DEFAULT_SETTINGS)
    if SETTINGS_PATH.exists():
        s.update(json.loads(SETTINGS_PATH.read_text(encoding="utf-8")))
    return s


def load_plan() -> dict:
    if not PLAN_PATH.exists():
        raise FileNotFoundError(
            f"{PLAN_PATH} missing. Run: python -m diet_planner.plan_parser"
        )
    return json.loads(PLAN_PATH.read_text(encoding="utf-8"))


@dataclass
class DayPosition:
    on: date
    week_index: int          # 0-3
    weekday: int             # 0=Mon .. 6=Sun
    week_name: str
    day: dict                # the parsed day dict (meals, totals, ...)

    @property
    def label(self) -> str:
        return f"{self.week_name} · {self.day['day']}"


def position_for(on: date, settings: dict | None = None, plan: dict | None = None) -> DayPosition:
    settings = settings or load_settings()
    plan = plan or load_plan()
    start = date.fromisoformat(settings["start_date"])
    days_since = max(0, (on - start).days)
    week_index = (days_since // 7) % len(plan["weeks"])
    weekday = on.weekday()
    week = plan["weeks"][week_index]
    # plan days are stored Mon..Sun; index by weekday, fall back by name.
    days = week["days"]
    day = days[weekday] if weekday < len(days) else days[-1]
    return DayPosition(on, week_index, weekday, week["name"], day)


def position_today(settings: dict | None = None, plan: dict | None = None) -> DayPosition:
    return position_for(today_ist(), settings, plan)
