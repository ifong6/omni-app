"""TinyDB-backed quick-action store.

Single JSON file at data_local_storage/config/quick_actions.json.
Seeds with a default set on first init so /agent/quick-actions never returns
an empty response out of the box.

Record shape matches backend/core/api_contract/request_models.py QuickActionItem:
    {id: int, label: str, icon_key: str, intent: str | None,
     placeholder: str | None, sort_order: int}
"""

from pathlib import Path
from typing import Any, Dict, List

from tinydb import TinyDB

from storage.locked_storage import LockedJSONStorage


_REPO_ROOT = Path(__file__).resolve().parent.parent.parent
_DB_PATH = _REPO_ROOT / "data_local_storage" / "config" / "quick_actions.json"


# Bump when _DEFAULT_ACTIONS changes so existing stores pick up the new set.
_SEED_VERSION = 3

_DEFAULT_ACTIONS: List[Dict[str, Any]] = [
    {
        "id": 1,
        "label": "See active job",
        "icon_key": "HiOutlineBriefcase",
        "intent": None,
        "placeholder": None,
        "prompt": "Show my active jobs",
        "sort_order": 1,
    },
    {
        "id": 2,
        "label": "Add new job",
        "icon_key": "HiOutlineClipboardList",
        "intent": "job:create",
        "placeholder": "Tell Omni about the new job…",
        "sort_order": 2,
    },
    {
        "id": 3,
        "label": "Create quotation",
        "icon_key": "HiOutlineDocumentText",
        "intent": "quotation:create",
        "placeholder": "Tell Omni about the quotation…",
        "sort_order": 3,
    },
    {
        "id": 4,
        "label": "Issue invoice",
        "icon_key": "HiOutlineCurrencyDollar",
        "intent": "invoice:create",
        "placeholder": "Tell Omni about the invoice…",
        "sort_order": 4,
    },
    {
        "id": 5,
        "label": "Reconcile",
        "icon_key": "HiOutlineSwitchHorizontal",
        "intent": None,
        "placeholder": None,
        "route": "/finance/reconcile/upload",
        "sort_order": 5,
    },
]


class TinyDBQuickActionStore:
    """Read-only-in-practice store: seeds defaults on first run, then lists them."""

    def __init__(self, path: Path = _DB_PATH):
        path.parent.mkdir(parents=True, exist_ok=True)
        self._db = TinyDB(str(path), storage=LockedJSONStorage, indent=2, ensure_ascii=False)
        self._table = self._db.table("quick_actions")
        meta = self._db.table("meta")
        stored = (meta.all() or [{}])[0].get("seed_version", 1)
        if not self._table.all() or stored < _SEED_VERSION:
            self._table.truncate()
            self._table.insert_multiple(_DEFAULT_ACTIONS)
            meta.truncate()
            meta.insert({"seed_version": _SEED_VERSION})

    def list_active(self) -> List[Dict[str, Any]]:
        rows = self._table.all()
        return sorted(rows, key=lambda r: r.get("sort_order", 0))


quick_action_db = TinyDBQuickActionStore()
