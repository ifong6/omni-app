import json
import os
from datetime import datetime
from typing import Any, Dict, List, Optional

# Log file path for NDJSON logs
LOG_FILE_PATH = "/Users/keven/Desktop/omni-app/.cursor/debug.log"

def _write_ndjson_log(payload: Dict[str, Any]) -> None:
    """
    Write a log entry to the NDJSON log file.
    
    Args:
        payload: The log data to write
    """
    try:
        os.makedirs(os.path.dirname(LOG_FILE_PATH), exist_ok=True)
        with open(LOG_FILE_PATH, 'a') as f:
            json.dump(payload, f)
            f.write('\n')
    except Exception:
        pass  # Silently fail if logging fails

def log_transform_debug(message: str, extra: Optional[Dict[str, Any]] = None) -> None:
    """
    Log a debug message related to the transform module.
    
    Args:
        message: The debug message to log
        extra: Additional context to include in the log
    """
    payload = {
        "timestamp": int(datetime.now().timestamp() * 1000),
        "message": message,
        "type": "TRANSFORM_DEBUG",
    }
    if extra:
        payload.update(extra)
    _write_ndjson_log(payload)

def log_formfield_transform(field_data: Dict[str, Any], location: str = "unknown") -> None:
    """
    Log FormField transformation attempt with all field data.
    
    Args:
        field_data: The field data being transformed
        location: Where in the code this transformation is happening
    """
    payload = {
        "timestamp": int(datetime.now().timestamp() * 1000),
        "message": f"Transforming FormField at {location}",
        "type": "TRANSFORM_DEBUG",
        "data": {
            "field_data": field_data,
            "has_value": "value" in field_data,
            "value": field_data.get("value", "MISSING"),
            "has_default_value": "default_value" in field_data,
            "default_value": field_data.get("default_value", "MISSING"),
            "field_keys": list(field_data.keys()),
            "has_required": "required" in field_data,
            "required": field_data.get("required", False),
            "has_placeholder": "placeholder" in field_data,
            "placeholder": field_data.get("placeholder", "")
        },
        "location": f"transform_debug_helpers.py:log_formfield_transform:{location}"
    }
    _write_ndjson_log(payload)

def log_transform_validation_error(error: Exception, field_data: Dict[str, Any], location: str = "unknown") -> None:
    """
    Log FormField validation error during transformation.
    
    Args:
        error: The validation error that occurred
        field_data: The field data that failed validation
        location: Where in the code this occurred
    """
    payload = {
        "timestamp": int(datetime.now().timestamp() * 1000),
        "message": f"FormField validation failed at {location}: {str(error)}",
        "type": "TRANSFORM_DEBUG",
        "data": {
            "error_type": type(error).__name__,
            "error_message": str(error),
            "field_data": field_data,
            "missing_fields": [k for k in ["key", "label", "value", "field_type"] if k not in field_data or field_data.get(k) in [None, ""]]
        },
        "location": f"transform_debug_helpers.py:log_transform_validation_error:{location}"
    }
    _write_ndjson_log(payload)

def log_html_optimization_start(html_length: int) -> None:
    """
    Log start of HTML optimization.
    
    Args:
        html_length: Length of the HTML being optimized
    """
    payload = {
        "timestamp": int(datetime.now().timestamp() * 1000),
        "message": f"Starting HTML optimization",
        "type": "TRANSFORM_DEBUG",
        "data": {"html_length": html_length},
        "location": "transform_debug_helpers.py:log_html_optimization_start"
    }
    _write_ndjson_log(payload)

def log_html_optimization_complete(html_length: int) -> None:
    """
    Log completion of HTML optimization.
    
    Args:
        html_length: Length of the optimized HTML
    """
    payload = {
        "timestamp": int(datetime.now().timestamp() * 1000),
        "message": f"HTML optimization completed",
        "type": "TRANSFORM_DEBUG",
        "data": {"html_length": html_length},
        "location": "transform_debug_helpers.py:log_html_optimization_complete"
    }
    _write_ndjson_log(payload)