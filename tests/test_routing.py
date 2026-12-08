import pytest
import respx

from common.errors import RouteNotFoundError, UpstreamUnavailableError
from common.geo import Coordinates
from planner.candidates import find_candidates
from planner.routing import get_route, parse_route
from stations.index import StationIndex
from tests.factories import make_station, osrm_payload, osrm_step

OSRM = "https://router.project-osrm.org"
START, FINISH = Coordinates(40.0, -100.0), Coordinates(40.0, -96.0)


def test_route_uses_reported_distance_and_one_cached_call(upstream: respx.MockRouter) -> None:
    payload = osrm_payload(osrm_step([START, (40.0, -98.0)], 110.0, "I 70"), osrm_step([(40.0, -98.0), FINISH], 105.0))
    call = upstream.get(url__startswith=OSRM).respond(json=payload)
    routes = [get_route(START, FINISH) for _ in range(2)]

    assert call.call_count == 1
    assert call.calls.last.request.url.path == "/route/v1/driving/-100.00000,40.00000;-96.00000,40.00000"
    for route in routes:
        assert route.distance_miles == pytest.approx(215.0)
        (section,) = route.sections
        assert section.highways == {"I-70"}
        assert (section.start_mile, section.end_mile) == pytest.approx((0.0, 110.0))
        assert route.point_at(55.0) == pytest.approx((40.0, -99.0))


def test_arrival_step_without_length_is_accepted() -> None:
    route = parse_route(osrm_payload(osrm_step([START, FINISH], 200.0), osrm_step([FINISH, FINISH], 0.0)))
    assert route.distance_miles == pytest.approx(200.0)


@pytest.mark.parametrize("code", ["NoRoute", "NoSegment"])
def test_missing_route_is_reported(code: str, upstream: respx.MockRouter) -> None:
    upstream.get(url__startswith=OSRM).respond(400, json={"code": code})
    with pytest.raises(RouteNotFoundError):
        get_route(START, FINISH)


@pytest.mark.parametrize("payload", [{"code": "InvalidQuery"}, {}, []])
def test_unexpected_payload_is_reported(payload: object) -> None:
    with pytest.raises(UpstreamUnavailableError):
        parse_route(payload)


def test_highway_match_is_local_and_detours_cost_more() -> None:
    route = parse_route(
        osrm_payload(
            osrm_step([START, (40.0, -98.0)], 106.0, "I 70"), osrm_step([(40.0, -98.0), FINISH], 106.0, "I 35")
        )
    )
    index = StationIndex(
        [
            make_station(1, 40.05, -99.0, address="I-70, EXIT 10"),
            make_station(2, 40.05, -97.0, address="I-70, EXIT 99"),
            make_station(3, 40.05, -96.9, address="US-81 & I-35"),
            make_station(4, 40.05, -99.5, address="I-35, EXIT 4"),
        ]
    )
    candidates = {c.station.opis_id: c for c in find_candidates(route, index, 10.0)}
    assert {opis_id: c.on_route for opis_id, c in candidates.items()} == {1: True, 2: False, 3: True, 4: False}
    assert candidates[1].stop_cost(10.0, 10.0) == 10.0
    detour = 2 * candidates[2].offset_miles / 10.0 * 3.0
    assert candidates[2].stop_cost(10.0, 10.0) == pytest.approx(10.0 + detour)
