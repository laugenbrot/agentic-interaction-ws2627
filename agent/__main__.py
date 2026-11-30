"""Entry point: reads the question from the command line and runs the agent."""

import sys

from openai import OpenAI

from .config import API_KEY, BASE_URL
from .loop import run_agent
from .runlog import RunLog


def main() -> int:
    # The question comes from the command line: python -m agent "..."
    user_task = " ".join(sys.argv[1:]).strip()
    if not user_task:
        print('Usage: python -m agent "your question"', file=sys.stderr)
        return 1

    log = RunLog()
    log.add("user_task", True, task=user_task)

    client = OpenAI(base_url=BASE_URL, api_key=API_KEY)
    return run_agent(client, user_task, log)


if __name__ == "__main__":
    sys.exit(main())
