from database.supabase.repo.base import BaseRepository
from database.supabase.db_enum import DBTable_Enum


ALLOWED_COLS = {
    "id", "label", "icon_key", "intent",
    "placeholder", "sort_order", "is_active", "created_at",
}


class QuickActionRepo(BaseRepository):
    def __init__(self):
        super().__init__(
            table=DBTable_Enum.QUICK_ACTION_TABLE,
            allowed_cols=ALLOWED_COLS,
        )

    def get_active_actions(self):
        """Return all active quick actions sorted by sort_order."""
        return self._fetch(
            f"SELECT id, label, icon_key, intent, placeholder, sort_order "
            f"FROM {self.table} "
            f"WHERE is_active = TRUE "
            f"ORDER BY sort_order ASC"
        )
