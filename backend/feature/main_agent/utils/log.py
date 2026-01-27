import os
import json
import logging
from typing import Any

LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO").upper()

logging.basicConfig(
    level=getattr(logging, LOG_LEVEL, logging.INFO),
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
)

def get_logger(name: str) -> logging.Logger:
    return logging.getLogger(name)

def jdump(obj: Any, limit: int = 1200) -> str:
    try:
        s = json.dumps(obj, ensure_ascii=False, default=str)
        return s if len(s) <= limit else s[:limit] + "...(truncated)"
    except Exception:
        s = str(obj)
        return s if len(s) <= limit else s[:limit] + "...(truncated)"
