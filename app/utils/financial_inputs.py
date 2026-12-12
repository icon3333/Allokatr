"""Numeric validation shared by holding and cash writes."""

import math


def nonnegative_number(value, field: str) -> float:
    try:
        number = float(value)
    except (ValueError, TypeError, OverflowError):
        raise ValueError(f"{field} must be a valid number") from None
    if isinstance(value, bool) or not math.isfinite(number) or number < 0:
        raise ValueError(f"{field} must be a finite, non-negative number")
    return number
