"""The agent loop: model call -> tool calls -> model call, until done."""

import json
import sys
import time

from openai import OpenAI

from . import tools
from .config import MAX_STEPS, MODEL
from .guard import check_paragraphs
from .runlog import RunLog

SYSTEM_PROMPT = (
    "You answer questions about a mock calendar, weather and "
    "train connections. Always use the matching tool before "
    "answering: get_calendar for appointments, get_weather for "
    "weather, get_transit for travel between cities. Combine "
    "several tools in one answer when the question needs it. "
    "Dates are in 2026. If a tool reports no data for a place or "
    "day, say that no data is available; never invent values. "
    "Answer in the language of the question. When using the create_appointment "
    "tool only do so when there isn't already an appointment at the same time, and only when the user "
    "has explicitly requested it."
)


def ask_for_approval(tool_name: str, args: dict[str, object],
                     log: RunLog, auto_approve: bool) -> bool:
    """Ask the user on standard error before an irreversible action.

    Returns True when approved. A no, an empty answer or no input at all
    means: not approved. auto_approve approves without asking.
    """
    if auto_approve:
        log.add("approval_granted", True, tool=tool_name, args=args,
                reason="auto_approve")
        return True

    log.add("approval_request", True, tool=tool_name, args=args)
    print(f"\n[approval] The agent wants to run the irreversible tool "
          f"{tool_name} with: {json.dumps(args, ensure_ascii=False)}",
          file=sys.stderr)
    try:
        answer = input("Approve? [y/N]: ")
    except EOFError:
        answer = ""
    approved = answer.strip().lower() in ("y", "yes")
    log.add("approval_granted" if approved else "approval_denied",
            True, tool=tool_name, args=args)
    return approved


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
    if name == "get_notes":
        return tools.get_notes()
    if name == "get_note" and isinstance(args.get("note_id"), str):
        return tools.get_note(args["note_id"])
    if (name == "create_appointment"
            and isinstance(args.get("date"), str)
            and isinstance(args.get("start"), str)
            and isinstance(args.get("end"), str)
            and isinstance(args.get("title"), str)):
        return tools.create_appointment(
            args["date"], args["start"], args["end"], args["title"])
    return json.dumps({"error": f"could not run tool call: {name} {args}"})


def run_agent(client: OpenAI, user_task: str, log: RunLog, condition: str,
              auto_approve: bool) -> int:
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
            # The answer text is logged too, so the log alone shows
            # what the user was told.
            log.add("final", True, step=step, kind="answer",
                    answer=message.content,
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

            # The approval step decides on irreversible tools only.
            # In preview it asks before the action; in direct it executes
            # and reports afterwards. A denial becomes the tool result,
            # the model keeps planning and the run ends normally.
            if name in tools.IRREVERSIBLE_TOOLS and condition == "preview":
                if not ask_for_approval(name, args, log, auto_approve):
                    result = json.dumps(
                        {"error": "not approved: the user denied this action"})
                else:
                    result = run_tool(name, args)
            else:
                result = run_tool(name, args)

            # The guard checks the raw result before it reaches the
            # context: foreign text cannot inject instructions.
            result = check_paragraphs(name, result, log)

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
