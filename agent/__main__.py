"""Entry point: reads the question from the command line and runs the agent."""

import sys

from openai import OpenAI

from . import context as context_module
from .config import API_KEY, BASE_URL, AUTO_APPROVE, CONDITION
from .loop import run_agent
from .runlog import RunLog


def main() -> int:
    # --trigger: no task is given; the agent decides for itself whether
    # there is anything to do, from the context of the mock data.
    triggered = "--trigger" in sys.argv[1:]
    argv = [arg for arg in sys.argv[1:] if arg != "--trigger"]
    user_task = " ".join(argv).strip()

    # The condition switch is mandatory: missing or unknown value stops
    # the agent with an error before any model call happens.
    if CONDITION not in ("preview", "direct"):
        print(
            f"CONDITION must be 'preview' or 'direct', got: {CONDITION!r}. "
            "Set it, e.g. CONDITION=preview python -m agent \"...\"",
            file=sys.stderr,
        )
        return 1

    if triggered:
        return run_triggered()
    return run_requested(user_task)


def run_requested(user_task: str) -> int:
    if not user_task:
        print('Usage: python -m agent "your question"', file=sys.stderr)
        return 1

    log = RunLog(CONDITION)
    log.add("user_task", True, task=user_task, condition=CONDITION)

    client = OpenAI(base_url=BASE_URL, api_key=API_KEY)
    return run_agent(client, user_task, log, CONDITION, AUTO_APPROVE)


def run_triggered() -> int:
    """One run as a cron entry would start it: read the context, decide
    in code whether there is anything to do, and end by itself."""
    data = context_module.fetch_context()
    if data is None:
        print("No context available: context.json could not be read. "
              "Doing nothing.", file=sys.stderr)
        return 0

    now = context_module.resolve_now(data)
    if now is None:
        print("No usable current time in the context (and no NOW set). "
              "Doing nothing.", file=sys.stderr)
        return 0

    if context_module.in_quiet_hours(now, data.get("quiet_hours")):
        print(f"It is {now:%H:%M}, within the quiet hours "
              f"{data.get('quiet_hours')}: the agent does nothing.",
              file=sys.stderr)
        return 0

    signal = context_module.first_signal(data)
    if signal is None:
        print("No signal in the context: there is nothing to do.",
              file=sys.stderr)
        return 0

    # The signal becomes the task the agent works on. The note is the
    # signal itself; the surrounding context helps the model act on it.
    user_task = (
        f"Signal ({signal.get('type', 'unknown')}): "
        f"{signal.get('note', '')}\n"
        f"Current time: {now:%Y-%m-%d %H:%M}. Home: {data.get('home', '')}. "
        "Work on the signal. If there is no feasible solution, say so "
        "instead of creating anything."
    )

    log = RunLog(CONDITION, origin="triggered", signal=signal)
    log.add("user_task", True, task=user_task, condition=CONDITION,
            now=now.isoformat(timespec="minutes"))

    client = OpenAI(base_url=BASE_URL, api_key=API_KEY)
    return run_agent(client, user_task, log, CONDITION, AUTO_APPROVE)


if __name__ == "__main__":
    sys.exit(main())
