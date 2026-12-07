"""Context: current time, quiet hours and signals from the mock data.

The triggered run (exercise 6) reads context.json on every start and the
code — not the model — decides from it whether there is anything to do.
"""

import json
from datetime import datetime

from . import tools
from .config import NOW_OVERRIDE


def fetch_context() -> dict | None:
    """GET {DATA_BASE_URL}/context.json. None when it cannot be read
    as a JSON object (404, network error, malformed JSON)."""
    raw = tools.fetch_data("context.json")
    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        return None
    if not isinstance(data, dict) or "error" in data:
        return None
    return data


def resolve_now(context: dict) -> datetime | None:
    """The effective current time: NOW from the environment replaces
    the time from the context (same format, e.g. 2026-10-29T23:10).
    None when neither is set or the value cannot be parsed."""
    raw = NOW_OVERRIDE or context.get("now")
    if not isinstance(raw, str):
        return None
    try:
        return datetime.strptime(raw, "%Y-%m-%dT%H:%M")
    except ValueError:
        return None


def in_quiet_hours(now: datetime, quiet_hours: object) -> bool:
    """True when now lies within the quiet-hours window [start, end).

    A window whose start lies after its end wraps over midnight,
    e.g. ["22:00", "07:00"]. No quiet hours configured means: not quiet.
    Quiet hours that are present but unreadable count as quiet: the
    agent then does nothing instead of risking an action blind.
    """
    if quiet_hours is None:
        return False
    if (not isinstance(quiet_hours, list) or len(quiet_hours) != 2
            or not all(isinstance(value, str) for value in quiet_hours)):
        return True
    try:
        start = datetime.strptime(quiet_hours[0], "%H:%M").time()
        end = datetime.strptime(quiet_hours[1], "%H:%M").time()
    except ValueError:
        return True
    current = now.time()
    if start <= end:
        return start <= current < end
    return current >= start or current < end


def first_signal(context: dict) -> dict | None:
    """The first signal of the context, or None when there is none."""
    signals = context.get("signals")
    if isinstance(signals, list) and signals and isinstance(signals[0], dict):
        return signals[0]
    return None
