"""Display formatters and input validators (pure, unit-tested)."""

from __future__ import annotations


def format_distance(m: float) -> str:
    if m < 1000:
        return f"{m:.0f} m"
    return f"{m / 1000:.1f} km"


def format_duration(total_s: float) -> str:
    total = int(total_s)
    h, rem = divmod(total, 3600)
    m, s = divmod(rem, 60)
    if h > 0:
        return f"{h}h {m}m"
    if m > 0:
        return f"{m}m {s}s"
    return f"{s}s"


def format_speed_ms(ms: float) -> str:
    return f"{ms * 3.6:.0f} km/h"


def normalize_join_code(raw: str) -> str:
    """Uppercase, strip spaces — auto-format for the Join Ride input."""
    return "".join(raw.upper().split())


def is_valid_join_code(code: str) -> bool:
    from app.utils.codes import JOIN_CODE_ALPHABET

    return len(code) == 6 and all(c in JOIN_CODE_ALPHABET for c in code)


def is_valid_email(email: str) -> bool:
    email = email.strip()
    if "@" not in email:
        return False
    local, _, domain = email.partition("@")
    return bool(local) and "." in domain and len(domain) >= 3
