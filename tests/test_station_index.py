import math
import random
from decimal import Decimal
from itertools import pairwise

import numpy as np
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from common.errors import StationDataMissingError
from common.geo import MILES_PER_DEGREE, Coordinates
from planner.polyline import cumulative_miles
from stations.index import StationIndex
from tests.factories import Point, make_station


def brute_force_offset(station: Point, line: list[Point]) -> float:
    x_scale = MILES_PER_DEGREE * math.cos(math.radians(station[0]))
    best = math.inf
    for (lat_a, lng_a), (lat_b, lng_b) in pairwise(line):
        ax, ay = (lng_a - station[1]) * x_scale, (lat_a - station[0]) * MILES_PER_DEGREE
        dx, dy = (lng_b - lng_a) * x_scale, (lat_b - lat_a) * MILES_PER_DEGREE
        length = dx * dx + dy * dy
        fraction = min(1.0, max(0.0, -(ax * dx + ay * dy) / length)) if length else 0.0
        best = min(best, math.hypot(ax + fraction * dx, ay + fraction * dy))
    return best


@settings(max_examples=60, deadline=None)
@given(st.integers(0, 10_000), st.integers(2, 90), st.sampled_from([2.0, 10.0, 25.0]))
def test_route_search_matches_brute_force(seed: int, point_count: int, radius: float) -> None:
    rng = random.Random(seed)  # noqa: S311
    line = [(rng.uniform(30, 47), rng.uniform(-120, -75))]
    for _ in range(point_count - 1):
        line.append((line[-1][0] + rng.uniform(-0.3, 0.3), line[-1][1] + rng.uniform(-0.3, 0.3)))
    stations = [
        make_station(i, lat + rng.gauss(0, 0.3), lng + rng.gauss(0, 0.3))
        for i, (lat, lng) in enumerate(rng.choices(line, k=60))
    ]
    coordinates = np.array(line)
    found = StationIndex(stations).near_route(coordinates, cumulative_miles(coordinates), radius)

    offsets = {s.opis_id: brute_force_offset(s.coordinates, line) for s in stations}
    expected = {opis_id for opis_id, offset in offsets.items() if offset <= radius}
    assert {nearby.station.opis_id for nearby in found} == expected
    assert [n.mile for n in found] == sorted(n.mile for n in found)
    for nearby in found:
        assert nearby.offset_miles == pytest.approx(offsets[nearby.station.opis_id], abs=1e-6)


def test_route_mile_is_interpolated_along_the_line() -> None:
    coordinates = np.array([(40.0, -100.0), (40.0, -98.0)])
    miles = cumulative_miles(coordinates)
    (nearby,) = StationIndex([make_station(1, 40.05, -99.5)]).near_route(coordinates, miles, 10)
    assert nearby.mile == pytest.approx(miles[-1] / 4, rel=1e-6)
    assert nearby.offset_miles == pytest.approx(0.05 * MILES_PER_DEGREE, rel=1e-6)


def test_no_stations_in_range_returns_empty() -> None:
    coordinates = np.array([(40.0, -100.0), (40.0, -98.0)])
    assert StationIndex([make_station(1, 45, -70)]).near_route(coordinates, cumulative_miles(coordinates), 10) == []


def test_cheapest_near_prefers_price_inside_the_radius_and_distance_outside() -> None:
    index = StationIndex(
        [
            make_station(1, 40.00, -100.0, price_per_gallon=Decimal("4.0")),
            make_station(2, 40.05, -100.0, price_per_gallon=Decimal("3.0")),
            make_station(3, 42.00, -100.0, price_per_gallon=Decimal("2.0")),
        ]
    )
    assert index.cheapest_near(Coordinates(40.0, -100.0), 10)[0].opis_id == 2
    station, distance = index.cheapest_near(Coordinates(43.0, -100.0), 10)
    assert station.opis_id == 3
    assert distance == pytest.approx(MILES_PER_DEGREE, rel=1e-3)


def test_empty_index_is_rejected() -> None:
    with pytest.raises(StationDataMissingError):
        StationIndex([])
