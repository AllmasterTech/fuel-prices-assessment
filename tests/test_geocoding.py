import httpx
import pytest
import respx

from common.errors import LocationNotFoundError, LocationOutsideUSAError, UpstreamUnavailableError
from locations.geocoding import resolve_location
from locations.models import PostalPlace
from locations.nominatim import _RateLimiter

NOMINATIM = "https://nominatim.openstreetmap.org"

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def _places() -> None:
    rows = [("60601", "Chicago", "CHICAGO", "IL", 41.88, -87.62), ("60616", "Chicago", "CHICAGO", "IL", 41.84, -87.64)]
    PostalPlace.objects.bulk_create(
        PostalPlace(postal_code=code, city=city, city_key=key, state=state, latitude=lat, longitude=lng)
        for code, city, key, state, lat, lng in rows
    )


def nominatim_result(country: str = "us") -> dict[str, object]:
    return {"lat": "41.9", "lon": "-87.6", "display_name": "Somewhere", "address": {"country_code": country}}


@pytest.mark.parametrize(
    "query",
    ["Chicago, IL", "chicago il", "Chicago, Illinois", "Chicago Illinois, USA", "  Chicago ,  IL, United States"],
)
def test_city_and_state_resolve_without_an_api_call(query: str, upstream: respx.MockRouter) -> None:
    location = resolve_location(query)
    assert location.name == "Chicago, IL"
    assert location.coordinates == pytest.approx((41.86, -87.63))
    assert not upstream.calls


@pytest.mark.parametrize("query", ["60601", "60601-1234", "Chicago, IL 60601", "Chicago IL 60601, USA"])
def test_postal_code_resolves_without_an_api_call(query: str, upstream: respx.MockRouter) -> None:
    assert resolve_location(query).name == "Chicago, IL 60601"
    assert not upstream.calls


def test_address_uses_nominatim_once_then_cache(upstream: respx.MockRouter) -> None:
    route = upstream.get(f"{NOMINATIM}/search").respond(json=[nominatim_result()])
    for query in ("233 S Wacker Dr, Chicago, IL", "233 s wacker dr, chicago, il"):
        assert resolve_location(query).coordinates == (41.9, -87.6)
    assert route.call_count == 1
    assert route.calls.last.request.headers["User-Agent"] == "fuel-route-planner/1.0"


def test_coordinates_are_checked_against_the_country(upstream: respx.MockRouter) -> None:
    upstream.get(f"{NOMINATIM}/reverse").respond(json=nominatim_result())
    assert resolve_location("41.5, -87.5").coordinates == (41.5, -87.5)


@pytest.mark.parametrize("query", ["Toronto, ON", "43.65,-79.38"])
def test_places_outside_the_usa_are_rejected(query: str, upstream: respx.MockRouter) -> None:
    upstream.get(f"{NOMINATIM}/search").respond(json=[nominatim_result("ca")])
    upstream.get(f"{NOMINATIM}/reverse").respond(json=nominatim_result("ca"))
    with pytest.raises(LocationOutsideUSAError):
        resolve_location(query)


@pytest.mark.parametrize(
    ("query", "payload"), [("Nowhereville, TX", []), ("10.0,-40.0", {"error": "Unable to geocode"}), ("95,-190", [])]
)
def test_unknown_places_are_reported(query: str, payload: object, upstream: respx.MockRouter) -> None:
    upstream.get(url__startswith=NOMINATIM).respond(json=payload)
    with pytest.raises(LocationNotFoundError):
        resolve_location(query)


def test_transient_failure_is_retried(upstream: respx.MockRouter) -> None:
    route = upstream.get(f"{NOMINATIM}/search")
    route.side_effect = [httpx.ConnectError("down"), httpx.Response(200, json=[nominatim_result()])]
    assert resolve_location("Some Place").name == "Somewhere"


@pytest.mark.parametrize(
    ("response", "attempts"),
    [(httpx.Response(500), 2), (httpx.Response(429), 1), (httpx.Response(200, text="<html>"), 1)],
)
def test_upstream_failures_are_reported(response: httpx.Response, attempts: int, upstream: respx.MockRouter) -> None:
    route = upstream.get(f"{NOMINATIM}/search").mock(return_value=response)
    with pytest.raises(UpstreamUnavailableError):
        resolve_location("Some Place")
    assert route.call_count == attempts


def test_rate_limiter_spaces_requests(monkeypatch: pytest.MonkeyPatch) -> None:
    sleeps: list[float] = []
    monkeypatch.setattr("locations.nominatim.time.monotonic", lambda: 100.0)
    monkeypatch.setattr("locations.nominatim.time.sleep", sleeps.append)
    limiter = _RateLimiter(1.0)
    limiter.wait()
    limiter.wait()
    assert sleeps == [1.0]
