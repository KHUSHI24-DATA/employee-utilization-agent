"""Checks that every hour and percentage in an answer came from a tool result, so an invented figure is flagged."""

import json
import re
from typing import Any

NUMBER = re.compile(r"(?<![\w.-])\d+(?:\.\d+)?")
FIGURE = re.compile(
    r"(?<![\w.§-])(\d+(?:\.\d+)?)[\s-]?(?:(?:planned|free|available|working|spare|extra|open) )?(%|percent\b|hours?\b|hrs?\b|h\b)",
    re.IGNORECASE,
)
CITATION = re.compile(r"\[[^\[\]]*§[^\[\]]*\]")


def _plain(value: str) -> str:
    return f"{float(value):g}"


def numbers_in(data: Any) -> set[str]:
    text = data if isinstance(data, str) else json.dumps(data, ensure_ascii=False)
    return {_plain(n) for n in NUMBER.findall(text)}


def check_numbers(answer: str, known: set[str]) -> dict[str, Any]:
    figures = {(_plain(n), "%" if unit.lower() in ("%", "percent") else " hours") for n, unit in FIGURE.findall(CITATION.sub("", answer))}
    unmatched = sorted(f"{n}{unit}" for n, unit in figures if n not in known)
    return {"checked": len(figures), "unmatched": unmatched}
