import threading
import time
from typing import Any

from django.conf import settings

from common.errors import LocationNotFoundError, LocationOutsideUSAError
from common.geo import Coordinates
from common.http import get_json

MIN_INTERVAL_SECONDS = 1.0


class _RateLimiter:
    """Nominatim's usage policy allows at most one request per second."""

    def __init__(self, interval: float) -> None:
        self._interval = interval
        self._lock = threading.Lock()
        self._next_allowed = 0.0

    def wait(self) -> None:
        with self._lock:
            delay = self._next_allowed - time.monotonic()
            if delay > 0:
                time.sleep(delay)
            self._next_allowed = time.monotonic() + self._interval


_limiter = _RateLimiter(MIN_INTERVAL_SECONDS)


def search(query: str) -> tuple[str, Coordinates]:
    results = _request("search", {"q": query, "limit": "1"})
    if not isinstance(results, list) or not results:
        raise LocationNotFoundError(f"Could not find a location for '{query}'.", query=query)
    return _parse(results[0], query)


def reverse(point: Coordinates) -> tuple[str, Coordinates]:
    query = f"{point.latitude},{point.longitude}"
    result = _request("reverse", {"lat": str(point.latitude), "lon": str(point.longitude), "zoom": "10"})
    if not isinstance(result, dict) or "error" in result:
        raise LocationNotFoundError(f"Could not find a location for '{query}'.", query=query)
    label, _ = _parse(result, query)
    return label, point


def _request(endpoint: str, params: dict[str, str]) -> Any:
    _limiter.wait()
    _, payload = get_json(
        "geocoding",
        f"{settings.NOMINATIM_BASE_URL}/{endpoint}",
        {**params, "format": "jsonv2", "addressdetails": "1", "accept-language": "en"},
    )
    return payload


def _parse(result: dict[str, Any], query: str) -> tuple[str, Coordinates]:
    label = str(result.get("display_name", query))
    if result.get("address", {}).get("country_code") != "us":
        raise LocationOutsideUSAError(f"'{query}' resolved to '{label}', which is outside the USA.", query=query)
    return label, Coordinates(float(result["lat"]), float(result["lon"]))
