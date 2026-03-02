from typing import List, Set


def validate_columns(columns: List[str], allowed: Set[str]) -> List[str]:
    """Validate that all column names are in the allowed set.

    Returns the validated column list.
    Raises ValueError if any column is not allowed.
    """
    invalid = [c for c in columns if c not in allowed]
    if invalid:
        raise ValueError(f"Invalid column(s): {invalid}. Allowed: {sorted(allowed)}")
    return columns
