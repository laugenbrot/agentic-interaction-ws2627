# agentic-interaction-ws2627

Agent for the course Agentic Interaction (WS 26/27, Ulm University).
Answers questions about a mock calendar by calling a tool: model → tool → model.

## Setup

```bash
python3.12 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

Create a `.env` file in the repository root (not committed):

```
OPENAI_BASE_URL=https://api.groq.com/openai/v1
MODEL=openai/gpt-oss-20b
OPENAI_API_KEY=your-key
DATA_BASE_URL=https://jhbelz.github.io/agentic-interaction-data/v1
```

Environment variables override the `.env` values.

## Run

```bash
python -m agent "Was steht am 29.10.2026 im Kalender?"
```

The answer goes to standard output, exit code 0. Each run writes a JSONL log
file into `logs/` (not committed).

## Exercise 5: plan preview and direct execution

```bash
CONDITION=preview python -m agent "Block one hour of buffer for me on 29 Oct 2026 at 17:00."
CONDITION=direct python -m agent "Block one hour of buffer for me on 29 Oct 2026 at 17:00."
```

- `preview` asks before every irreversible action (`create_appointment`),
  one at a time; plan, question and report go to standard error.
- `direct` executes and reports afterwards.
- A no, an empty answer or no input means: not approved — the run ends
  normally and nothing is written. `AUTO_APPROVE=1` approves without asking.
- Without `CONDITION` or with any other value the agent does not start.
- The approval dialog violates two Amershi guidelines: **G9** (support
  efficient correction) — the user can only approve or deny, not edit the
  proposed appointment; and **G16** (convey the consequences of user
  actions) — the prompt does not say that a "yes" permanently appends to
  `var/calendar.jsonl` with no undo.
