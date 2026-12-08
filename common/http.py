import logging
from functools import lru_cache
from typing import Any

import httpx
from django.conf import settings

from common.errors import UpstreamUnavailableError

logger = logging.getLogger(__name__)

MAX_ATTEMPTS = 2


@lru_cache(maxsize=1)
def get_client() -> httpx.Client:
    return httpx.Client(
        timeout=settings.HTTP_TIMEOUT_SECONDS,
        headers={"User-Agent": settings.HTTP_USER_AGENT},
        limits=httpx.Limits(max_keepalive_connections=10, keepalive_expiry=60.0),
    )


def get_json(service: str, url: str, params: dict[str, str]) -> tuple[int, Any]:
    for attempt in range(1, MAX_ATTEMPTS + 1):
        try:
            response = get_client().get(url, params=params)
        except httpx.TransportError as exc:
            logger.warning("%s attempt %d failed: %s", service, attempt, type(exc).__name__)
            continue
        if response.status_code >= 500:
            logger.warning("%s attempt %d returned %d", service, attempt, response.status_code)
            continue
        if response.status_code in {403, 429}:
            logger.warning("%s refused the request with %d", service, response.status_code)
            break
        try:
            return response.status_code, response.json()
        except ValueError:
            logger.warning("%s returned a non-JSON body", service)
            break
    raise UpstreamUnavailableError(f"The {service} service is unavailable. Try again shortly.", service=service)
