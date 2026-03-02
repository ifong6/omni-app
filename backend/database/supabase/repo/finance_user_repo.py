from typing import Any, Dict, List, Optional
from database.supabase.repo.base import BaseRepository
from database.supabase.db_enum import DBTable_Enum

ALLOWED_COLS = {
    "id",
    "quotation_template_status",
    "invoice_template_status",
    "receipt_template_status",
    "is_app_unlocked",
}

TEMPLATE_STATUS_COLS = [
    "quotation_template_status",
    "invoice_template_status",
    "receipt_template_status",
]


class FinanceUserRepo(BaseRepository):
    def __init__(self):
        super().__init__(
            table=DBTable_Enum.USER_TABLE,
            allowed_cols=ALLOWED_COLS,
        )

    def ensure_exists(self, user_id: str) -> Dict[str, Any]:
        """Insert user row if not present, return the row either way."""
        rows = self._fetch(
            f"INSERT INTO {self.table} (id) VALUES (%s) "
            f"ON CONFLICT (id) DO NOTHING "
            f"RETURNING *",
            (user_id,),
        )
        if rows:
            return rows[0]
        return self.find_one_by("id", user_id) or {}

    def get_template_status(self, user_id: str) -> Optional[Dict[str, Any]]:
        """Return the template status columns + is_app_unlocked for a user."""
        row = self.find_one_by("id", user_id)
        if not row:
            row = self.ensure_exists(user_id)
        return row

    def assign_defaults(self, user_id: str) -> Dict[str, Any]:
        """Set any 'missing' template statuses to 'default' and unlock the app."""
        self.ensure_exists(user_id)
        rows = self._fetch(
            f"UPDATE {self.table} SET "
            f"  quotation_template_status = CASE WHEN quotation_template_status = 'missing' THEN 'default' ELSE quotation_template_status END, "
            f"  invoice_template_status   = CASE WHEN invoice_template_status   = 'missing' THEN 'default' ELSE invoice_template_status END, "
            f"  receipt_template_status   = CASE WHEN receipt_template_status   = 'missing' THEN 'default' ELSE receipt_template_status END, "
            f"  is_app_unlocked = TRUE "
            f"WHERE id = %s "
            f"RETURNING *",
            (user_id,),
        )
        return rows[0] if rows else {}

    def update_template_status(
        self, user_id: str, doc_type: str, status: str
    ) -> Dict[str, Any]:
        """Update a single template status column by doc_type key."""
        col = f"{doc_type}_template_status"
        if col not in ALLOWED_COLS:
            raise ValueError(f"Invalid doc_type: {doc_type}")

        self.ensure_exists(user_id)
        data = {col: status}

        # Auto-unlock if all templates are no longer 'missing'
        rows = self.update_where(data, "id = %s", (user_id,))
        if rows:
            row = rows[0]
            all_set = all(
                row.get(c) != "missing" for c in TEMPLATE_STATUS_COLS
            )
            if all_set and not row.get("is_app_unlocked"):
                rows = self.update_where(
                    {"is_app_unlocked": True}, "id = %s", (user_id,)
                )
                return rows[0] if rows else row
            return row
        return {}
