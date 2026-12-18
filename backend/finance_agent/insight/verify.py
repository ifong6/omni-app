"""Number check: every figure in the Insight Agent's text must be one the system computed.

The LLM may reword ("一半", "大部分") but may not produce a number that is not in the facts it was
given. Tolerances follow how people shorten figures: a % may be rounded to the nearest whole number
(50.7% -> 51%), an amount in 萬 to its shown decimal (78,200 -> 7.8 萬); any other number must match.
Record numbers (JICP-26-17-1, INV-…, AP-…) are ignored on both sides.
"""

from __future__ import annotations

import re
from typing import List, Tuple

_RECORD_NO = re.compile(r"(?<![A-Za-z0-9])[A-Z]{1,5}(?:-[A-Z]{1,5})*(?:-\d+)+(?![0-9])")
# ASCII-only lookbehind: Chinese characters count as \w, and 逾期222日 must still yield 222.
_NUMBER = re.compile(r"(?<![A-Za-z0-9.])\$?(\d[\d,]*(?:\.\d+)?)\s*(萬|万|%|M(?![A-Za-z])|[kK](?![A-Za-z]))?")

Num = Tuple[float, str]      # (value, kind) kind: pct | wan | num


def numbers(text: str) -> List[Num]:
    out: List[Num] = []
    for m in _NUMBER.finditer(_RECORD_NO.sub(" ", text or "")):
        raw, unit = m.group(1), m.group(2) or ""
        try:
            value = float(raw.replace(",", ""))
        except ValueError:
            continue
        if unit == "%":
            out.append((value, "pct"))
        elif unit in ("萬", "万"):
            out.append((value * 10_000, "wan"))
        elif unit == "M":
            out.append((value * 1_000_000, "wan"))
        elif unit in ("k", "K"):
            out.append((value * 1_000, "wan"))
        else:
            out.append((value, "num"))
    return out


def unknown_numbers(text: str, facts_text: str) -> List[str]:
    """The figures in `text` that do not come from `facts_text` (empty = the text passes)."""
    allowed = [abs(v) for v, _ in numbers(facts_text)]
    bad = []
    for value, kind in numbers(text):
        value = abs(value)
        if kind == "pct":                      # 100% is a reference point ("above 100%"), never a claim
            ok = value == 100 or any(abs(a - value) <= 0.5 for a in allowed)
        elif kind == "wan":
            ok = any(abs(a - value) <= 500 or abs(a - value) / max(a, 1) <= 0.005 for a in allowed)
        else:
            ok = any(abs(a - value) < 0.01 for a in allowed)
        if not ok:
            bad.append(f"{value:g}" if kind != "pct" else f"{value:g}%")
    return bad


def forbidden_words(text: str, words: List[str]) -> List[str]:
    """The advice words (insights.never_say) that appear in `text`; English matched case-insensitively
    on word boundaries, Chinese as substrings."""
    found = []
    low = (text or "").lower()
    for w in words or []:
        w = str(w).strip()
        if not w:
            continue
        if w.isascii():
            if re.search(r"(?<![a-z])" + re.escape(w.lower()) + r"(?![a-z])", low):
                found.append(w)
        elif w in (text or ""):
            found.append(w)
    return found
