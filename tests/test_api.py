from decimal import Decimal
from urllib.parse import parse_qs, urlsplit

import httpx
import pytest
import respx
from django.test import Client
from django.urls import reverse
from rest_framework.throttling import AnonRateThrottle

from locations.models import PostalPlace
from stations.models import FuelStation
from tests.factories import osrm_payload, osrm_step

OSRM = "https://router.project-osrm.org"
TRIP = {"start": "Alpha, KS", "finish": "Omega, KS"}

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def _places() -> None:
    for code, city, longitude in [("66001", "Alpha", -100.0), ("66002", "Omega", -86.0)]:
        PostalPlace.objects.create(
            postal_code=code, city=city, city_key=city.upper(), state="KS", latitude=40.0, longitude=longitude
        )


@pytest.fixture
def stations() -> None:
    for opis_id, longitude, price in [(1, -100.0, "3.5"), (2, -95.0, "3.0"), (3, -91.0, "3.2"), (4, -91.5, "4.5")]:
        FuelStation.objects.create(
            opis_id=opis_id, name=f"Stop {opis_id}", address="I-70, EXIT 5", city="Town", state="KS",
            price_per_gallon=Decimal(price), latitude=40.01, longitude=longitude,
        )  # fmt: skip


@pytest.fixture
def osrm(upstream: respx.MockRouter) -> respx.Route:
    payload = osrm_payload(osrm_step([(40.0, -100.0), (40.0, -86.0)], 742.0, "I 70"), hours=11.04)
    return upstream.get(url__startswith=OSRM).respond(json=payload)


def get_plan(client: Client, **params: str) -> httpx.Response:
    return client.get(reverse("route-plan"), params or TRIP)  # type: ignore[return-value]


def test_plan_contains_route_stops_and_totals(client: Client, stations: None, osrm: respx.Route) -> None:
    response = get_plan(client)
    body = response.json()

    assert response.status_code == 200
    assert osrm.call_count == 1
    assert body["summary"]["distance_miles"] == 742.0
    assert body["summary"]["duration_hours"] == 11.0
    assert body["summary"]["fuel_stop_count"] == len(body["fuel_stops"]) == 1
    assert Decimal(body["summary"]["total_gallons"]) == Decimal("74.200")
    assert body["fuel_stops"][0]["station"]["opis_id"] == 2
    assert body["fuel_stops"][0]["on_route"] is True
    assert body["start"]["name"] == "Alpha, KS"
    assert body["route"]["geometry"]["type"] == "LineString"
    assert body["route"]["geometry"]["coordinates"][0] == [-100.0, 40.0]


def test_costs_add_up_to_the_cent(client: Client, stations: None, osrm: respx.Route) -> None:
    body = get_plan(client).json()
    purchases = [body["starting_fuel"], *body["fuel_stops"]]
    for purchase in purchases:
        expected = Decimal(purchase["gallons"]) * Decimal(purchase["price_per_gallon"])
        assert Decimal(purchase["cost"]) == expected.quantize(Decimal("0.01"))
    assert sum(Decimal(p["cost"]) for p in purchases) == Decimal(body["summary"]["total_fuel_cost"])


def test_repeated_requests_reuse_the_route(client: Client, stations: None, osrm: respx.Route) -> None:
    first, second = get_plan(client).json(), get_plan(client).json()
    assert first == second
    assert osrm.call_count == 1


def test_map_url_renders_the_same_plan_without_another_call(client: Client, stations: None, osrm: respx.Route) -> None:
    body = get_plan(client).json()
    parts = urlsplit(body["map_url"])
    assert parse_qs(parts.query) == {key: [value] for key, value in TRIP.items()}

    page = client.get(f"{parts.path}?{parts.query}")
    assert page.status_code == 200
    assert body["summary"]["total_fuel_cost"] in page.content.decode()
    assert page.headers["Referrer-Policy"] == "strict-origin-when-cross-origin"
    assert osrm.call_count == 1


def test_map_escapes_station_names(client: Client, stations: None, osrm: respx.Route) -> None:
    FuelStation.objects.update(name="<script>alert(1)</script>")
    page = client.get(reverse("route-map"), TRIP).content.decode()
    assert "<script>alert(1)" not in page


@pytest.mark.parametrize("params", [{"start": "Alpha, KS"}, {"start": " ", "finish": "Omega, KS"}])
def test_missing_parameters_are_rejected(client: Client, params: dict[str, str]) -> None:
    response = get_plan(client, **params)
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "invalid_request"


def test_identical_locations_are_rejected(client: Client, stations: None) -> None:
    response = get_plan(client, start="Alpha, KS", finish="alpha kansas")
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "identical_locations"


def test_unreachable_gap_is_explained(client: Client, stations: None, osrm: respx.Route) -> None:
    FuelStation.objects.exclude(opis_id=1).delete()
    response = get_plan(client)
    assert response.status_code == 422
    error = response.json()["error"]
    assert error["code"] == "no_feasible_fuel_plan"
    assert error["details"]["range_miles"] == 500.0
    page = client.get(reverse("route-map"), TRIP)
    assert page.status_code == 422
    assert "No fuel station" in page.content.decode()


def test_routing_outage_returns_503(client: Client, stations: None, upstream: respx.MockRouter) -> None:
    upstream.get(url__startswith=OSRM).mock(side_effect=httpx.ConnectTimeout("slow"))
    response = get_plan(client)
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "upstream_unavailable"


def test_missing_station_data_returns_503(client: Client) -> None:
    response = get_plan(client)
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "station_data_missing"


def test_only_get_is_allowed(client: Client) -> None:
    response = client.post(reverse("route-plan"), TRIP)
    assert response.status_code == 405
    assert response.json()["error"]["code"] == "method_not_allowed"


def test_requests_are_throttled(
    client: Client, stations: None, osrm: respx.Route, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(AnonRateThrottle, "THROTTLE_RATES", {"anon": "1/min"})
    assert get_plan(client).status_code == 200
    response = get_plan(client)
    assert response.status_code == 429
    assert response.json()["error"]["code"] == "throttled"


@pytest.mark.parametrize("name", ["schema", "docs"])
def test_documentation_is_served(client: Client, name: str) -> None:
    assert client.get(reverse(name)).status_code == 200
