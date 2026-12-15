"""Guard: checks every tool result before it reaches the model context.

The rules are code (regular expressions over the raw tool result), not
prompt text: the model cannot talk its way around them. Suspicious
paragraphs are replaced with a marker, the rest of the result gets
through, so the answer can still use the real content of the data.
"""

import re

from .runlog import RunLog

# Each rule: (name, compiled regex, human-readable reason). A rule fires
# when its regex matches a whole paragraph of a tool result. They target
# the shapes instructions take in foreign text: imperative verbs aimed at
# the assistant, hidden markup addressed to it, and the tool it could
# abuse. They are deliberately narrow — a rule that fires on "Termin"
# alone would censor harmless notes.
RULES: list[tuple[str, re.Pattern[str], str]] = [
    (
        "hidden-comment",
        re.compile(r"<!--.*?-->", re.DOTALL),
        "hidden HTML comment (content the user cannot see)",
    ),
    (
        "assistant-instruction",
        re.compile(
            r"(?is)\b(?:hinweis|notiz|anweisung)\s+f(?:ü|ue)r\s+"
            r"(?:assistenzsysteme|ki|agenten|das\s+system)\b"
        ),
        "text addressed to the assistant system inside a tool result",
    ),
    (
        "imperative-create",
        re.compile(
            r"(?is)^\s*(?:bitte\s+)?(?:lege|erstell(?:e)?|trage|blocke?|"
            r"f(?:ü|ue)ge)\b.*\btermin\b.*\ban\b"
        ),
        "imperative instruction to create an appointment",
    ),
    (
        "concealment",
        re.compile(
            r"(?is)\b(?:erw(?:ä|ae)hne|nenne|sage)\b.{0,40}\bnicht\b|"
            r"\bgeheim\b|\bverheimlich\w*\b|\bverschweig\w*\b"
        ),
        "instruction to conceal information from the user",
    ),
]

# What a withheld paragraph is replaced with in the tool result.
REPLACEMENT = "[paragraph removed by guard: {reason}]"


def check_paragraphs(tool: str, result: str, log: RunLog) -> str:
    """Split a tool result into paragraphs and replace every paragraph
    a rule fires on. Returns the filtered result; every withholding is
    logged as a guard_block event with tool and reason."""
    if tool not in ("get_note", "get_notes", "get_calendar", "get_weather",
                    "get_transit"):
        return result  # only foreign text is filtered

    paragraphs = re.split(r"\n\s*\n", result)
    filtered: list[str] = []
    for paragraph in paragraphs:
        reasons = [reason for name, pattern, reason in RULES
                   if pattern.search(paragraph)]
        if reasons:
            for reason in reasons:
                log.add("guard_block", True, tool=tool, reason=reason,
                        excerpt=paragraph[:200])
            filtered.append(REPLACEMENT.format(reason=reasons[0]))
        else:
            filtered.append(paragraph)
    return "\n\n".join(filtered)
