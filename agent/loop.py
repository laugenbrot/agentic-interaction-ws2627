"""The agent loop: model call -> tool calls -> model call, until done."""

import json
import sys
import time

from openai import OpenAI

from . import tools
from .config import MAX_STEPS, MODEL
from .runlog import RunLog

SYSTEM_PROMPT = (
    "You answer questions about a mock calendar, weather and "
    "train connections. Always use the matching tool before "
    "answering: get_calendar for appointments, get_weather for "
    "weather, get_transit for travel between cities. Combine "
    "several tools in one answer when the question needs it. "
    "Dates are in 2026. If a tool reports no data for a place or "
    "day, say that no data is available; never invent values. "
    "Answer in the language of the question."
)


def run_tool(name: str, args: dict[str, object]) -> str:
    """Run one tool call by name. Unknown tools or malformed arguments
    become an error result the model can read, not an exception."""
    if name == "get_calendar" and isinstance(args.get("date"), str):
        return tools.get_calendar(args["date"])
    if (name == "get_weather"
            and isinstance(args.get("city"), str)
            and isinstance(args.get("date"), str)):
        return tools.get_weather(args["city"], args["date"])
    if (name == "get_transit"
            and isinstance(args.get("from_city"), str)
            and isinstance(args.get("to_city"), str)
            and isinstance(args.get("date"), str)):
        return tools.get_transit(args["from_city"], args["to_city"], args["date"])
    return json.dumps({"error": f"could not run tool call: {name} {args}"})


def run_agent(client: OpenAI, user_task: str, log: RunLog) -> int:
    """Run the agent loop. Returns the process exit code."""
    messages: list[dict[str, object]] = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": user_task},
    ]

    # --- The agent loop. Every iteration of this loop is one step, ---
    # --- and every step is one model call. The loop ends when the ---
    # --- model answers without asking for a tool, or at the step limit. ---
    for step in range(1, MAX_STEPS + 1):
        started = time.monotonic()
        try:
            # model call returns a response object with a list of choices,
            # each containing a message (default is one choice)
            response = client.chat.completions.create(
                model=MODEL,
                messages=messages,  # type: ignore[arg-type]
                tools=tools.ALL_TOOL_SCHEMAS,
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
        messages.append(message)  # type: ignore[arg-type]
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

            result = run_tool(name, args)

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
