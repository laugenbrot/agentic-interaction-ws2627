import json
import os
import sys
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import urlopen

from dotenv import load_dotenv
from openai import OpenAI

# Read .env first; real environment variables keep precedence because
# load_dotenv() does not overwrite variables that are already set.
load_dotenv()

BASE_URL = os.environ["OPENAI_BASE_URL"]
MODEL = os.environ["MODEL"]
API_KEY = os.environ["OPENAI_API_KEY"]
DATA_BASE_URL = os.environ["DATA_BASE_URL"]

# Hard stop so no run can go on forever.
MAX_STEPS = 10


def fetch_data(path: str) -> str:
    """GET {DATA_BASE_URL}/{path}. 404 means: no data (not an error)."""
    url = f"{DATA_BASE_URL}/{path}"
    try:
        with urlopen(url, timeout=10) as response:
            return response.read().decode("utf-8") # bytes to str
    except HTTPError as error:
        if error.code == 404:
            return json.dumps({"error": f"no data for {path}"})
        raise # re-raise other HTTP errors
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

LOG_DIR = Path("logs")


class RunLog:
    """Writes one JSONL file per run: one JSON object per line."""

    def __init__(self) -> None:
        LOG_DIR.mkdir(exist_ok=True) # create logs/ if its missing
        self.run_id = uuid.uuid4().hex
        # timestamp of the session start, local time, e.g. 2026-11-17T07-37-08
        # (":" is not allowed in filenames on all systems, so it becomes "-")
        started_at = datetime.now().isoformat(timespec="seconds")
        self.path = LOG_DIR / f"{started_at.replace(':', '-')}_{self.run_id}.jsonl"

    # example: add("tool_call", ok=True, tool="get_calendar", date="2023-01-01")
    def add(self, event: str, ok: bool, **fields) -> None:
        record = {
            "ts": datetime.now(timezone.utc).isoformat(),
            "run_id": self.run_id,
            "event": event,
            "ok": ok,
            "model": MODEL,
            **fields,
        }
        # creates/appends to the log file
        # json.dumps() dir as json string
        # ensure_ascii=False for umlauts
        with self.path.open("a", encoding="utf-8") as file:
            file.write(json.dumps(record, ensure_ascii=False) + "\n")


def main() -> int:
    # The question comes from the command line: python -m agent "..."
    user_task = " ".join(sys.argv[1:]).strip()
    if not user_task:
        print('Usage: python -m agent "your question"', file=sys.stderr)
        return 1

    log = RunLog()
    log.add("user_task", True, task=user_task)

    client = OpenAI(base_url=BASE_URL, api_key=API_KEY)
    messages = [
        {
            "role": "system",
            "content": (
                "You answer questions about a mock calendar, weather and "
                "train connections. Always use the matching tool before "
                "answering: get_calendar for appointments, get_weather for "
                "weather, get_transit for travel between cities. Combine "
                "several tools in one answer when the question needs it. "
                "Dates are in 2026. If a tool reports no data for a place or "
                "day, say that no data is available; never invent values. "
                "Answer in the language of the question."
            ),
        },
        {"role": "user", "content": user_task},
    ]

    # --- The agent loop. Every iteration of this loop is one step, ---
    # --- and every step is one model call. The loop ends when the ---
    # --- model answers without asking for a tool, or at the step limit. ---
    for step in range(1, MAX_STEPS + 1):
        started = time.monotonic()
        try:
            # model call returns a response object with a list of choices, each containing a message (default is one choice)
            response = client.chat.completions.create(
                model=MODEL,
                messages=messages,
                tools=ALL_TOOL_SCHEMAS,
            )
        except Exception as error:
            log.add("error", False, message=str(error),
                    duration_ms=int((time.monotonic() - started) * 1000))
            print(f"Model request failed: {error}", file=sys.stderr)
            return 1

        message = response.choices[0].message

        if not message.tool_calls:
            # Model answered directly: the agent decided it is done.
            log.add("final", True, step=step, kind="answer",
                    duration_ms=int((time.monotonic() - started) * 1000))
            print(message.content)
            return 0

        # --- Run the tool(s) the model asked for. A failing single step ---
        # --- must not abort the whole run: every error becomes a tool ---
        # --- result the model can read and react to. ---
        messages.append(message)
        for tool_call in message.tool_calls:
            # Broken arguments are contained like any other tool error.
            try:
                args = json.loads(tool_call.function.arguments or "{}")
                if not isinstance(args, dict):
                    args = {}
            except json.JSONDecodeError:
                args = {}

            name = tool_call.function.name
            log.add("tool_call", True, step=step, tool=name, args=args)

            if name == "get_calendar" and isinstance(args.get("date"), str):
                result = get_calendar(args["date"])
            elif (name == "get_weather"
                  and isinstance(args.get("city"), str)
                  and isinstance(args.get("date"), str)):
                result = get_weather(args["city"], args["date"])
            elif (name == "get_transit"
                  and isinstance(args.get("from_city"), str)
                  and isinstance(args.get("to_city"), str)
                  and isinstance(args.get("date"), str)):
                result = get_transit(args["from_city"], args["to_city"], args["date"])
            else:
                # Unknown tool or malformed arguments: report back to the
                # model instead of raising.
                result = json.dumps({"error": f"could not run tool call: {name} {args}"})

            log.add("tool_result", True, step=step, tool=name,
                    result=result if len(result) <= 500 else result[:500] + " [truncated]")
            messages.append({
                "role": "tool",
                "tool_call_id": tool_call.id,
                "content": result,
            })

    # The step limit was reached: the run ends as an error, not a success.
    log.add("final", False, kind="step_limit", step=MAX_STEPS,
            message=f"step limit of {MAX_STEPS} reached; agent did not finish")
    print(f"Step limit of {MAX_STEPS} reached; the task was not finished.",
          file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main()) 

