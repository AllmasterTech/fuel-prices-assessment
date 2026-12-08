import hashlib
import re
from dataclasses import dataclass

from django.conf import settings
from django.core.cache import cache

from common.errors import LocationNotFoundError
from common.geo import Coordinates
from locations import nominatim, selectors
from locations.states import parse_state

_COORDINATES = re.compile(r"(-?\d{1,2}(?:\.\d+)?)\s*,\s*(-?\d{1,3}(?:\.\d+)?)")
_POSTAL_CODE = re.compile(r"(\d{5})(?:-\d{4})?")
_CITY_STATE_POSTAL_CODE = re.compile(r"[^\d,]+,?\s+[A-Za-z. ]+\s+(\d{5})(?:-\d{4})?")
_COUNTRY_SUFFIX = re.compile(r"[\s,]+(?:USA|U\.S\.A\.|US|U\.S\.|United States(?: of America)?)$", re.IGNORECASE)
_MAX_STATE_WORDS = 3


@dataclass(frozen=True, slots=True)
class Location:
    query: str
    name: str
    coordinates: Coordinates


def resolve_location(query: str) -> Location:
    text = " ".join(query.split())
    local = _resolve_locally(_COUNTRY_SUFFIX.sub("", text))
    name, coordinates = local if local is not None else _resolve_remotely(text)
    return Location(query=query, name=name, coordinates=coordinates)


def _resolve_locally(text: str) -> tuple[str, Coordinates] | None:
    postal_match = _POSTAL_CODE.fullmatch(text) or _CITY_STATE_POSTAL_CODE.fullmatch(text)
    if postal_match:
        return selectors.get_postal_code(postal_code=postal_match[1])
    city_state = _split_city_state(text)
    return selectors.get_city(city=city_state[0], state=city_state[1]) if city_state else None


def _split_city_state(text: str) -> tuple[str, str] | None:
    if "," in text:
        city, _, state_text = text.rpartition(",")
        state = parse_state(state_text)
        return (city.strip(), state) if state and city.strip() else None
    words = text.split()
    for count in range(min(_MAX_STATE_WORDS, len(words) - 1), 0, -1):
        state = parse_state(" ".join(words[-count:]))
        if state:
            return " ".join(words[:-count]), state
    return None


def _resolve_remotely(text: str) -> tuple[str, Coordinates]:
    key = f"geocode:{hashlib.sha256(text.lower().encode()).hexdigest()}"
    cached: tuple[str, Coordinates] | None = cache.get(key)
    if cached is not None:
        return cached
    match = _COORDINATES.fullmatch(text)
    result = nominatim.reverse(_parse_coordinates(match)) if match else nominatim.search(text)
    cache.set(key, result, settings.GEOCODE_CACHE_SECONDS)
    return result


def _parse_coordinates(match: re.Match[str]) -> Coordinates:
    point = Coordinates(float(match[1]), float(match[2]))
    if abs(point.latitude) > 90 or abs(point.longitude) > 180:
        raise LocationNotFoundError(f"'{match[0]}' is not a valid latitude and longitude.", query=match[0])
    return point
