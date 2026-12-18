"""Job numbers, driven by omni-staged.yaml -> job_types.

    number_format: "{prefix}-{yy}-{seq:02d}-{item}"   ->   JCP-26-01-1

Job numbers are the only numbers with a running count: `seq` is ONE count per
year shared by all job types — +1 from the highest seq any job used this year
(the job store is the source of truth), restarting at 01 in a new year. Jobs of
one type created in one request share the seq and count `item` 1, 2, 3.
Quotation / invoice / receipt numbers reuse the job number instead.
"""

from __future__ import annotations

import re
import string
from datetime import datetime
from typing import Dict, List, Optional

from storage.tinydb_job_store import job_db
from util_services.prompt_registry import JobTypeDef, job_types

_FIELD_PATTERNS = {"yy": r"\d{2}", "seq": r"\d+", "item": r"\d+"}


def current_yy() -> int:
    return int(datetime.now().strftime("%y"))


def job_no_regex(prefix: Optional[str] = None) -> re.Pattern:
    """Regex for job numbers in the configured format (one prefix, or any type's)."""
    prefixes = [prefix] if prefix else [t.prefix for t in job_types().types]
    parts: List[str] = []
    for literal, field, _spec, _conv in string.Formatter().parse(job_types().number_format):
        parts.append(re.escape(literal))
        if field == "prefix":
            parts.append("(?P<prefix>" + "|".join(map(re.escape, prefixes)) + ")")
        elif field:
            parts.append(f"(?P<{field}>{_FIELD_PATTERNS.get(field, '.+?')})")
    return re.compile("^" + "".join(parts) + "$", re.IGNORECASE)


def parse_job_no(job_no: str) -> Optional[Dict[str, object]]:
    """{"prefix", "yy", "seq", "item"} for a well-formed job number, else None."""
    m = job_no_regex().match((job_no or "").strip())
    if not m:
        return None
    g = m.groupdict()
    return {"prefix": g["prefix"].upper(), "yy": int(g["yy"]), "seq": int(g["seq"]), "item": int(g["item"])}


def latest_seq(yy: int) -> int:
    """Highest seq used by ANY job type in year `yy` (0 when none — e.g. a new year)."""
    best = 0
    for row in job_db.list_all():
        parsed = parse_job_no(row.get("job_no") or "")
        if parsed and parsed["yy"] == yy:
            best = max(best, int(parsed["seq"]))
    return best


def render_job_no(job_type: JobTypeDef, yy: int, seq: int, item: int) -> str:
    return job_types().number_format.format(prefix=job_type.prefix, yy=f"{yy:02d}", seq=seq, item=item)
