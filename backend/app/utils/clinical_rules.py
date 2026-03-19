"""
Rule-based clinical safety checks used before and after AI reconciliation.
"""
from __future__ import annotations
import re

# ── Reliability weights ──────────────────────────────────────────────────────
RELIABILITY_WEIGHTS: dict[str, float] = {
    "high": 1.0,
    "medium": 0.7,
    "low": 0.4,
}

# ── Physiological ranges ─────────────────────────────────────────────────────
BP_SYSTOLIC_RANGE = (50, 300)
BP_DIASTOLIC_RANGE = (20, 200)
HEART_RATE_RANGE = (20, 300)
TEMP_F_RANGE = (90.0, 110.0)
TEMP_C_RANGE = (32.0, 43.0)
SPO2_RANGE = (50.0, 100.0)


def parse_blood_pressure(bp_str: str) -> tuple[int, int] | None:
    """Parse 'systolic/diastolic' string. Returns None if unparseable."""
    match = re.match(r"(\d+)\s*/\s*(\d+)", bp_str.strip())
    if not match:
        return None
    return int(match.group(1)), int(match.group(2))


def is_bp_plausible(bp_str: str) -> bool:
    parsed = parse_blood_pressure(bp_str)
    if parsed is None:
        return False
    sys, dia = parsed
    return (
        BP_SYSTOLIC_RANGE[0] <= sys <= BP_SYSTOLIC_RANGE[1]
        and BP_DIASTOLIC_RANGE[0] <= dia <= BP_DIASTOLIC_RANGE[1]
        and sys > dia
    )


def is_heart_rate_plausible(hr: float) -> bool:
    return HEART_RATE_RANGE[0] <= hr <= HEART_RATE_RANGE[1]


def is_temperature_plausible(temp: float) -> bool:
    # Accept both Fahrenheit and Celsius ranges
    return TEMP_F_RANGE[0] <= temp <= TEMP_F_RANGE[1] or TEMP_C_RANGE[0] <= temp <= TEMP_C_RANGE[1]


def is_spo2_plausible(spo2: float) -> bool:
    return SPO2_RANGE[0] <= spo2 <= SPO2_RANGE[1]


def get_reliability_weight(reliability: str) -> float:
    return RELIABILITY_WEIGHTS.get(reliability, 0.4)
