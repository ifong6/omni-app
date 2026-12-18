"""Thread-safe, cached JSON storage for the TinyDB stores.

1. Thread safety. TinyDB's JSONStorage keeps ONE open file handle per store and
   reads it with seek(0) + json.load. FastAPI runs sync endpoints on a thread
   pool, so two requests reading the same store at once (the iOS app loads a
   list and the tab badge counts in parallel) move each other's file position —
   one of them reads an empty string and fails with "JSONDecodeError: Expecting
   value" (HTTP 500). Every read and write goes through one process-wide
   re-entrant lock.

2. Speed. TinyDB re-reads and re-parses the whole file on EVERY query, and the
   dashboards make several queries per job — with a few hundred jobs that is
   thousands of full-file parses per request (the Jobs list took ~14 s). The
   parsed content is kept and reused until the file changes on disk (size or
   modification time — so writes by the other server process are picked up).

   The cached dict is what TinyDB reads; TinyDB itself copies each document it
   returns, and its own updates go through write(), which refreshes the cache.
"""

import os
import threading
from typing import Any, Dict, Optional, Tuple

from tinydb.storages import JSONStorage

_LOCK = threading.RLock()


class LockedJSONStorage(JSONStorage):
    """JSONStorage whose reads and writes never interleave across threads, and
    whose parsed content is reused until the file changes."""

    def __init__(self, path: str, *args: Any, **kwargs: Any) -> None:
        super().__init__(path, *args, **kwargs)
        self._cache: Optional[Dict[str, Dict[str, Any]]] = None
        self._cache_key: Optional[Tuple[int, int]] = None

    def _file_key(self) -> Tuple[int, int]:
        st = os.fstat(self._handle.fileno())
        return st.st_mtime_ns, st.st_size

    def read(self) -> Optional[Dict[str, Dict[str, Any]]]:
        with _LOCK:
            key = self._file_key()
            if self._cache is not None and key == self._cache_key:
                return self._cache
            data = super().read()
            self._cache, self._cache_key = data, key
            return data

    def write(self, data: Dict[str, Dict[str, Any]]) -> None:
        with _LOCK:
            super().write(data)
            self._cache, self._cache_key = data, self._file_key()
