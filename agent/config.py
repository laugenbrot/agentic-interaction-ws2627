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
