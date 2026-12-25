"""Conditions of the flow blocks IF, AND/OR and RMM branch."""
from __future__ import annotations

import json
import re
from typing import Any


def eval_flow_condition(ctx: dict[str, Any], field: str, op: str, expected: Any) -> tuple[bool, str]:
    """Evaluate a single IF/AND/OR condition against flow ctx (stdout, exit_code, JSON keys, metrics)."""
    aliases = {
        "stdout": "prev.output",
        "output": "prev.output",
        "stderr": "prev.stderr",
        "exit_code": "prev.exit_code",
        "exitCode": "prev.exit_code",
    }
    key = aliases.get(str(field or "").strip(), str(field or "").strip())
    actual = ctx.get(key)
    if actual is None and key and isinstance(ctx.get("prev.output"), str):
        raw_out = ctx["prev.output"].strip()
        if raw_out.startswith("{"):
            try:
                jobj = json.loads(raw_out)
                cur = jobj
                for part in key.split("."):
                    if isinstance(cur, dict) and part in cur:
                        cur = cur[part]
                    else:
                        cur = None
                        break
                actual = cur
            except Exception:
                pass
    act_str = "" if actual is None else str(actual)
    exp_str = "" if expected is None else str(expected)
    op_n = str(op or "==").strip().lower()

    def _to_num(v: str) -> float | None:
        try:
            return float(v.strip())
        except Exception:
            return None

    matched = False
    if op_n in ("==", "eq", "equals"):
        matched = act_str.strip().lower() == exp_str.strip().lower()
    elif op_n in ("!=", "ne", "not_equals"):
        matched = act_str.strip().lower() != exp_str.strip().lower()
    elif op_n == "contains":
        matched = exp_str.lower() in act_str.lower()
    elif op_n == "not_contains":
        matched = exp_str.lower() not in act_str.lower()
    elif op_n == "regex":
        try:
            matched = bool(re.search(exp_str, act_str, re.I))
        except Exception:
            matched = False
    elif op_n in (">", "<", ">=", "<="):
        an, en = _to_num(act_str), _to_num(exp_str)
        if an is not None and en is not None:
            matched = (an > en) if op_n == ">" else ((an < en) if op_n == "<" else ((an >= en) if op_n == ">=" else (an <= en)))
    return matched, f"{key} ({act_str[:48]!r}) {op_n} {exp_str[:48]!r} => {'TRUE' if matched else 'FALSE'}"
