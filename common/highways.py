import re

from locations.states import STATE_CODES

_STATION_HIGHWAY = re.compile(r"\b(I|US|SR|FM|[A-Z]{2})(?:\s+HWY)?[\s-]*(\d+[A-Z]?)\b")
_ROUTE_HIGHWAY = re.compile(r"^(I|US|FM|K|M|[A-Z]{2})[\s-](\d+[A-Z]?)\b")
_STATE_PREFIX_ALIASES = {"K": "KS", "M": "MI"}


def parse_address_highways(address: str, state: str) -> frozenset[str]:
    highways = set()
    for prefix, number in _STATION_HIGHWAY.findall(address.upper()):
        if prefix in {"I", "US", "FM"}:
            highways.add(f"{prefix}-{number}")
        elif prefix in {"SR", state}:
            highways.add(f"{state}-{number}")
    return frozenset(highways)


def parse_route_highways(ref: str) -> frozenset[str]:
    highways = set()
    for part in ref.upper().split(";"):
        match = _ROUTE_HIGHWAY.match(part.strip())
        if match is None:
            continue
        prefix = _STATE_PREFIX_ALIASES.get(match[1], match[1])
        if prefix in {"I", "US", "FM"} or prefix in STATE_CODES:
            highways.add(f"{prefix}-{match[2]}")
    return frozenset(highways)
