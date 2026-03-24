"""
JSX Repair — Validate JSX with sucrase (Node), fix with LLM if invalid.

Flow:
  1. Write JSX to a temp file
  2. Run `node validate_jsx.js <file>` via subprocess
  3. If parse fails → send JSX + error to Claude → retry (max 2 attempts)
  4. Return (repaired_jsx, fixes_applied)
"""

import logging
import subprocess
import tempfile
from pathlib import Path
from typing import Any, Dict, Tuple

from pydantic import BaseModel

logger = logging.getLogger(__name__)

VALIDATE_SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "validate_jsx.js"
MAX_REPAIR_ATTEMPTS = 2


class JsxRepairOutput(BaseModel):
    fixed_jsx: str


def validate_jsx(jsx_code: str) -> str | None:
    """
    Validate JSX by parsing with sucrase via Node subprocess.

    Returns None if valid, or the error message string if invalid.
    """
    with tempfile.NamedTemporaryFile(
        mode="w", suffix=".jsx", delete=False, encoding="utf-8"
    ) as f:
        f.write(jsx_code)
        tmp_path = f.name

    try:
        proc = subprocess.run(
            ["node", str(VALIDATE_SCRIPT), tmp_path],
            capture_output=True,
            text=True,
            timeout=15,
        )
        if proc.returncode == 0:
            return None  # Valid
        return proc.stderr.strip() or "Unknown parse error"
    except subprocess.TimeoutExpired:
        return "JSX validation timed out"
    except FileNotFoundError:
        logger.warning("Node.js not found — skipping JSX validation")
        return None  # Can't validate, assume OK
    finally:
        Path(tmp_path).unlink(missing_ok=True)


def _build_repair_prompt(jsx_code: str, error_msg: str) -> str:
    return f"""The following React JSX component has a syntax error that prevents it from parsing.

## Error
```
{error_msg}
```

## Broken JSX
```jsx
{jsx_code}
```

## Instructions
- Fix ONLY the syntax error(s) described above.
- Do NOT change the component logic, layout, styling, or structure.
- Do NOT add or remove features.
- PRESERVE all custom components exactly as-is: <SignatureField>, <LogoUploader>, and any other non-HTML JSX tags. These are valid React components defined externally — do NOT replace them with plain HTML.
- Return the complete, corrected JSX component.
"""


def repair_jsx(jsx_code: str) -> Tuple[str, list[str]]:
    """
    Validate JSX and repair with LLM if needed.

    Returns:
        (final_jsx, list_of_fixes_applied)
    """
    fixes: list[str] = []

    # Step 1: Validate
    error = validate_jsx(jsx_code)
    if error is None:
        logger.info("JSX validation passed — no repair needed")
        return jsx_code, fixes

    logger.warning(f"JSX validation failed: {error}")

    # Step 2: LLM repair loop
    from util_services.llm_wrapper import invoke_llm
    from ..config.settings import settings

    current_jsx = jsx_code
    current_error = error

    for attempt in range(1, MAX_REPAIR_ATTEMPTS + 1):
        logger.info(f"JSX repair attempt {attempt}/{MAX_REPAIR_ATTEMPTS}")
        fixes.append(f"Attempt {attempt}: {current_error}")

        prompt = _build_repair_prompt(current_jsx, current_error)
        try:
            result: JsxRepairOutput = invoke_llm(
                prompt=prompt,
                response_model=JsxRepairOutput,
                llm_model=settings.CLAUDE_MODEL,
            )
            current_jsx = result.fixed_jsx
        except Exception as exc:
            logger.error(f"LLM repair call failed: {exc}")
            fixes.append(f"LLM call failed: {exc}")
            break

        # Re-validate
        new_error = validate_jsx(current_jsx)
        if new_error is None:
            fixes.append(f"Fixed on attempt {attempt}")
            logger.info(f"JSX repair succeeded on attempt {attempt}")
            return current_jsx, fixes

        current_error = new_error
        logger.warning(f"Still invalid after attempt {attempt}: {current_error}")

    # Exhausted retries — return best effort
    fixes.append("WARNING: JSX may still have syntax errors after max repair attempts")
    logger.warning("JSX repair exhausted retries — returning best effort")
    return current_jsx, fixes
