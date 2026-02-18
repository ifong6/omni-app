import logging
import os
import sys
from typing import Any, Dict, Optional

# Initialize logger for core module debugging
logger = logging.getLogger(__name__)
logger.setLevel(logging.DEBUG)

# Console handler for core debug logs
console_handler = logging.StreamHandler(sys.stdout)
console_handler.setLevel(logging.DEBUG)

# Formatter for core logs
core_formatter = logging.Formatter(
    '%(asctime)s - %(name)s - %(levelname)s - CORE_DEBUG - %(message)s'
)
console_handler.setFormatter(core_formatter)

# Add handler to logger
logger.addHandler(console_handler)

def log_core_debug(message: str, extra: Optional[Dict[str, Any]] = None) -> None:
    """
    Log a debug message related to the core module.
    
    Args:
        message: The debug message to log
        extra: Additional context to include in the log
    """
    logger.debug(message, extra=extra)