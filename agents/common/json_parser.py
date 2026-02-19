"""Robust JSON extraction from LLM output.

qwen3-32b (and other reasoning models) may wrap JSON in:
  - <think>...</think> blocks
  - ```json ... ``` fences
  - Surrounding prose text

This helper handles all cases gracefully.
"""

import json
import re


def extract_json(text: str, fallback: dict | None = None) -> dict:
    """Extract the first valid JSON object from LLM text output.

    Strategy (in order):
      1. Strip <think>...</think> blocks
      2. Direct json.loads
      3. ```json ... ``` fence
      4. Any ``` ... ``` fence
      5. First { ... } span in the text

    Args:
        text: Raw LLM response string.
        fallback: Returned if all strategies fail. Defaults to {}.

    Returns:
        Parsed dict, or fallback on failure.
    """
    if fallback is None:
        fallback = {}

    # Strip reasoning blocks emitted by qwen3 / deepseek-r1 style models
    cleaned = re.sub(r"<think>.*?</think>", "", text, flags=re.DOTALL).strip()

    # 1 — Direct parse
    try:
        return json.loads(cleaned)
    except (json.JSONDecodeError, ValueError):
        pass

    # 2 — ```json fence
    m = re.search(r"```json\s*(.*?)```", cleaned, re.DOTALL)
    if m:
        try:
            return json.loads(m.group(1).strip())
        except (json.JSONDecodeError, ValueError):
            pass

    # 3 — Any ``` fence
    m = re.search(r"```\s*(.*?)```", cleaned, re.DOTALL)
    if m:
        try:
            return json.loads(m.group(1).strip())
        except (json.JSONDecodeError, ValueError):
            pass

    # 4 — Greedy first { ... } block
    m = re.search(r"\{.*\}", cleaned, re.DOTALL)
    if m:
        try:
            return json.loads(m.group(0))
        except (json.JSONDecodeError, ValueError):
            pass

    return fallback
