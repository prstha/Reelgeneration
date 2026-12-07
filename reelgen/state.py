"""topics_log.json memory: rotation, zero-repeat context, Sunday feedback loop."""
from __future__ import annotations

import datetime as dt
import json
from pathlib import Path

from . import config


def load_log(path: Path = config.TOPICS_LOG) -> dict:
    if not path.exists():
        return {"episodes": [], "winning_patterns": []}
    data = json.loads(path.read_text(encoding="utf-8"))
    data.setdefault("episodes", [])
    data.setdefault("winning_patterns", [])
    return data


def save_log(data: dict, path: Path = config.TOPICS_LOG) -> None:
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def pillar_for(date: dt.date) -> str:
    return config.PILLARS[date.timetuple().tm_yday % 5]


def recent_episodes(data: dict, n: int = config.RECENT_WINDOW) -> list[dict]:
    return data["episodes"][-n:]


def already_ran(data: dict, date: dt.date) -> bool:
    return any(ep.get("date") == date.isoformat() for ep in data["episodes"])


def weekly_feedback(data: dict, today: dt.date) -> list[dict] | None:
    """On Sundays, return last-7-day episodes that have performance data, best first."""
    if today.weekday() != 6:
        return None
    start = today - dt.timedelta(days=7)
    scored = []
    for ep in data["episodes"]:
        try:
            d = dt.date.fromisoformat(ep["date"])
        except (KeyError, ValueError):
            continue
        if not (start <= d < today):
            continue
        if ep.get("views_48h") is None and ep.get("hold_3s_pct") is None:
            continue
        scored.append(ep)
    if not scored:
        return None
    scored.sort(key=lambda e: (e.get("hold_3s_pct") or 0, e.get("views_48h") or 0), reverse=True)
    return scored


def append_episode(data: dict, date: dt.date, script: dict) -> dict:
    entry = {
        "date": date.isoformat(),
        "pillar": script["pillar"],
        "title": script["title"],
        "hook": script["loop_hook"],
        "seed": script["seed"],
        "views_48h": None,
        "hold_3s_pct": None,
    }
    data["episodes"].append(entry)
    return entry
