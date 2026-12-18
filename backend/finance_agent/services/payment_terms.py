"""One payment-deadline rule for client invoices and vendor bills (omni-staged.yaml → payment_terms).

A record is due `default_days` after its date unless the user gave a deadline (a date, or a number of
days). The deadline is stored on the record when it is made, and the reply states it so the user can
override it.
"""

from datetime import date, timedelta
from typing import Optional, Tuple

from util_services.prompt_registry import payment_terms_config

_FALLBACK_DAYS = 30


def _cfg() -> dict:
    return payment_terms_config() or {}


def default_days() -> int:
    return int(_cfg().get("default_days") or _FALLBACK_DAYS)


def _parse(value) -> Optional[date]:
    if isinstance(value, date):
        return value
    try:
        return date.fromisoformat(str(value)[:10]) if value else None
    except ValueError:
        return None


def due_date(start: Optional[date], given_date=None, given_days: Optional[int] = None) -> Tuple[Optional[date], bool]:
    """(deadline, used_default). The user's date wins, then their number of days, then the default."""
    start = _parse(start) or date.today()
    if (d := _parse(given_date)):
        return d, False
    if given_days:
        return start + timedelta(days=int(given_days)), False
    return start + timedelta(days=default_days()), True


def mention(due: date, used_default: bool, lang: str) -> str:
    """The line the reply adds: the deadline, and — when it is the default — that the user can change it."""
    templates = (_cfg().get("mention") or {}).get("default" if used_default else "given") or {}
    text = templates.get(lang) or templates.get("english") or ""
    days = default_days()
    shown = f"{due.month}月{due.day}日" if lang != "english" else due.strftime("%-d %b %Y")
    return text.format(days=days, due=shown) if text else ""
