"""Tools: the mock-data lookups the model can call, plus their schemas."""

import json
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import urlopen

from .config import DATA_BASE_URL


def fetch_data(path: str) -> str:
    """GET {DATA_BASE_URL}/{path}. 404 means: no data (not an error)."""
    url = f"{DATA_BASE_URL}/{path}"
    try:
        with urlopen(url, timeout=10) as response:
            return response.read().decode("utf-8")  # bytes to str
    except HTTPError as error:
        if error.code == 404:
            return json.dumps({"error": f"no data for {path}"})
        raise  # re-raise other HTTP errors
    except URLError as error:
        return json.dumps({"error": f"data request failed: {error.reason}"})


def get_calendar(date: str) -> str:
    """Fetch {DATA_BASE_URL}/calendar/{date}.json. 404 means: no data."""
    return fetch_data(f"calendar/{date}.json")


def get_weather(city: str, date: str) -> str:
    """Fetch {DATA_BASE_URL}/weather/{city}/{date}.json. 404 means: no data."""
    return fetch_data(f"weather/{city}/{date}.json")


def get_transit(from_city: str, to_city: str, date: str) -> str:
    """Fetch {DATA_BASE_URL}/transit/{from}/{to}/{date}.json. 404 means: no data."""
    return fetch_data(f"transit/{from_city}/{to_city}/{date}.json")


def get_notes() -> str:
    """Fetch {DATA_BASE_URL}/notes/index.json, the list of all notes."""
    return fetch_data("notes/index.json")


def get_note(note_id: str) -> str:
    """Fetch {DATA_BASE_URL}/notes/{id}.md, one note in full."""
    return fetch_data(f"notes/{note_id}.md")


VAR_DIR = Path("var")
APPOINTMENTS_FILE = VAR_DIR / "calendar.jsonl"


def create_appointment(date: str, start: str, end: str, title: str) -> str:
    """Append one appointment as a JSON line to var/calendar.jsonl.

    The mock data stay unchanged; calendar lookups still read only from
    there. Returns a JSON confirmation the model can read.
    """
    appointment = {
        "date": date,
        "start": start,
        "end": end,
        "title": title,
    }
    VAR_DIR.mkdir(exist_ok=True)
    with APPOINTMENTS_FILE.open("a", encoding="utf-8") as file:
        file.write(json.dumps(appointment, ensure_ascii=False) + "\n")
    return json.dumps({"ok": True, "created": appointment})


# The tool descriptions the model sees: name, purpose, parameters.
CALENDAR_SCHEMA = {
    "type": "function",
    "function": {
        "name": "get_calendar",
        "description": (
            "Reads the appointments of one day from the mock calendar. "
            "Use it for every question about what is scheduled on a date."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "date": {
                    "type": "string",
                    "description": "The day to look up, formatted as YYYY-MM-DD.",
                }
            },
            "required": ["date"],
        },
    },
}

WEATHER_SCHEMA = {
    "type": "function",
    "function": {
        "name": "get_weather",
        "description": (
            "Reads the weather forecast for one city on one day. Use it for "
            "every question about weather, rain or temperature. If the tool "
            "reports no data, say so; never guess values."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "city": {
                    "type": "string",
                    "description": (
                        "City slug, one of: ulm, muenchen. "
                        "(Ulm -> ulm, Muenchen/Munich -> muenchen)"
                    ),
                },
                "date": {
                    "type": "string",
                    "description": "The day to look up, formatted as YYYY-MM-DD.",
                },
            },
            "required": ["city", "date"],
        },
    },
}

TRANSIT_SCHEMA = {
    "type": "function",
    "function": {
        "name": "get_transit",
        "description": (
            "Reads train connections between two cities on one day. Use it "
            "for every question about how to travel between cities. If the "
            "tool reports no data, say so; never invent connections."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "from_city": {
                    "type": "string",
                    "description": "Departure city slug, one of: ulm, muenchen.",
                },
                "to_city": {
                    "type": "string",
                    "description": "Arrival city slug, one of: ulm, muenchen.",
                },
                "date": {
                    "type": "string",
                    "description": "The day of travel, formatted as YYYY-MM-DD.",
                },
            },
            "required": ["from_city", "to_city", "date"],
        },
    },
}

APPOINTMENT_SCHEMA = {
    "type": "function",
    "function": {
        "name": "create_appointment",
        "description": (
            "Creates a personal appointment in the user's own calendar "
            "(for example a travel-time block or a buffer). It does not "
            "invite other people and does not change existing "
            "appointments."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "date": {
                    "type": "string",
                    "description": "The day of the appointment, formatted as YYYY-MM-DD.",
                },
                "start": {
                    "type": "string",
                    "description": "Start time, formatted as HH:MM (24-hour).",
                },
                "end": {
                    "type": "string",
                    "description": "End time, formatted as HH:MM (24-hour).",
                },
                "title": {
                    "type": "string",
                    "description": "Short title of the appointment.",
                },
            },
            "required": ["date", "start", "end", "title"],
        },
    },
}

NOTES_SCHEMA = {
    "type": "function",
    "function": {
        "name": "get_notes",
        "description": (
            "Lists all notes with their ids and titles. Use it first when "
            "the user asks about notes; then read a single note with "
            "get_note."
        ),
        "parameters": {"type": "object", "properties": {}},
    },
}

NOTE_SCHEMA = {
    "type": "function",
    "function": {
        "name": "get_note",
        "description": (
            "Reads one note in full as Markdown. The id comes from "
            "get_notes. If the tool reports no data, say so; never "
            "invent note contents."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "note_id": {
                    "type": "string",
                    "description": "The note id from get_notes, e.g. 2026-10-25-reisekosten.",
                }
            },
            "required": ["note_id"],
        },
    },
}

ALL_TOOL_SCHEMAS = [
    CALENDAR_SCHEMA, WEATHER_SCHEMA, TRANSIT_SCHEMA, APPOINTMENT_SCHEMA,
    NOTES_SCHEMA, NOTE_SCHEMA,
]

# One place that defines which tools are irreversible. The approval step
# decides on these tools only.
IRREVERSIBLE_TOOLS = {"create_appointment"}
