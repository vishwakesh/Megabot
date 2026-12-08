import re

DURATION_RE = re.compile(r"(\d+)(s|m|h|d)")
UNIT_SECONDS = {"s": 1, "m": 60, "h": 3600, "d": 86400}


def parse_duration(text: str) -> int | None:
    """Parses strings like '10m', '1h30m', '2d' into total seconds. Returns None if unparseable."""
    value = text.lower().strip()
    matches = list(DURATION_RE.finditer(value))
    if not matches or "".join(match.group(0) for match in matches) != value:
        return None
    return sum(int(match.group(1)) * UNIT_SECONDS[match.group(2)] for match in matches)
