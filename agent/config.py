"""Configuration: reads .env once, exposes the settings every module needs."""

import os

from dotenv import load_dotenv

# Read .env first; real environment variables keep precedence because
# load_dotenv() does not overwrite variables that are already set.
load_dotenv()

BASE_URL: str = os.environ["OPENAI_BASE_URL"]
MODEL: str = os.environ["MODEL"]
API_KEY: str = os.environ["OPENAI_API_KEY"]
DATA_BASE_URL: str = os.environ["DATA_BASE_URL"]

# Hard stop so no run can go on forever.
MAX_STEPS: int = 10

# Exercise 5 switch: preview shows the plan and asks before every
# irreversible action, direct executes and reports afterwards.
# Validated in __main__; the model never learns which condition it runs in.
CONDITION: str | None = os.environ.get("CONDITION")

# AUTO_APPROVE=1 approves irreversible actions without asking.
AUTO_APPROVE: bool = os.environ.get("AUTO_APPROVE") == "1"

# Exercise 6: NOW replaces the time from the context (same format,
# e.g. 2026-10-29T23:10). Validated in context.resolve_now.
NOW_OVERRIDE: str | None = os.environ.get("NOW")
