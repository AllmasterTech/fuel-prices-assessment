from collections.abc import Iterator

import pytest
import respx
from django.core.cache import caches

from locations import nominatim
from stations.index import get_station_index


@pytest.fixture(autouse=True)
def _isolated_state(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    monkeypatch.setattr(nominatim, "_limiter", nominatim._RateLimiter(0))
    yield
    for cache in caches.all():
        cache.clear()
    get_station_index.cache_clear()


@pytest.fixture
def upstream() -> Iterator[respx.MockRouter]:
    with respx.mock(assert_all_called=False) as router:
        yield router
