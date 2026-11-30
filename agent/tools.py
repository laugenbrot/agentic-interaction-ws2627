"""Tools: the mock-data lookups the model can call, plus their schemas."""

import json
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

ALL_TOOL_SCHEMAS = [CALENDAR_SCHEMA, WEATHER_SCHEMA, TRANSIT_SCHEMA]
