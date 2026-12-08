import math
import random
import time

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from common.errors import NoFeasibleFuelPlanError
from planner.optimizer import FuelOption, Purchase, plan_fuel

RANGE, MPG, STEP = 500, 10, 10


def solve(options: list[FuelOption], distance: float) -> list[Purchase]:
    return plan_fuel(options, distance, range_miles=RANGE, miles_per_gallon=MPG)


def exhaustive_minimum(options: list[FuelOption], distance: int) -> float:
    """Independent oracle: every tank level in 10-mile steps. Exact when all miles are multiples of 10."""
    levels = RANGE // STEP
    stops = [int(option.mile) // STEP for option in options] + [distance // STEP]
    cost = [0.0] + [math.inf] * levels
    for index, option in enumerate(options):
        bought, running = [], math.inf
        for level in range(levels + 1):
            running = min(running + STEP / MPG * option.price_per_gallon, cost[level] + option.stop_cost)
            bought.append(running)
        cost = [min(pair) for pair in zip(cost, bought, strict=True)]
        leg = stops[index + 1] - stops[index]
        cost = [cost[level + leg] if level + leg <= levels else math.inf for level in range(levels + 1)]
    return min(cost)


def replay(options: list[FuelOption], purchases: list[Purchase], distance: float) -> float:
    """Drive the plan, checking tank limits, and return its total objective."""
    bought = {purchase.option_index: purchase.gallons for purchase in purchases}
    assert len(bought) == len(purchases)
    tank = cost = position = 0.0
    for index, option in enumerate(options):
        tank -= option.mile - position
        position = option.mile
        assert tank >= -1e-6
        if index in bought:
            assert bought[index] > 0
            tank += bought[index] * MPG
            cost += bought[index] * option.price_per_gallon + option.stop_cost
            assert tank <= RANGE + 1e-6
    assert tank == pytest.approx(distance - position, abs=1e-6)
    return cost


@st.composite
def problems(draw: st.DrawFn) -> tuple[list[FuelOption], int]:
    distance = draw(st.integers(1, 250)) * STEP
    price = st.sampled_from([2.69, 2.99, 3.0, 3.07, 3.43, 3.9, 4.77, 6.4])
    miles = draw(st.lists(st.integers(0, distance // STEP - 1), max_size=25).map(sorted))
    stops = [FuelOption(mile * STEP, draw(price), draw(st.sampled_from([0.0, 1.5, 10.0, 22.25]))) for mile in miles]
    return [FuelOption(0.0, draw(price)), *stops], distance


@settings(max_examples=500, deadline=None)
@given(problems())
def test_plan_is_feasible_and_matches_exhaustive_search(problem: tuple[list[FuelOption], int]) -> None:
    options, distance = problem
    expected = exhaustive_minimum(options, distance)
    if math.isinf(expected):
        with pytest.raises(NoFeasibleFuelPlanError):
            solve(options, distance)
    else:
        assert replay(options, solve(options, distance), distance) == pytest.approx(expected, abs=1e-6)


def test_short_trip_is_fuelled_entirely_at_the_origin() -> None:
    assert solve([FuelOption(0, 3.0), FuelOption(60, 2.0, 100.0)], 120) == [Purchase(0, 12.0)]


def test_trip_of_exactly_one_tank_needs_no_stop() -> None:
    assert solve([FuelOption(0, 3.0)], 500) == [Purchase(0, 50.0)]


def test_gap_of_exactly_one_tank_is_feasible() -> None:
    assert solve([FuelOption(0, 3.0), FuelOption(500, 4.0)], 1000) == [Purchase(0, 50.0), Purchase(1, 50.0)]


@pytest.mark.parametrize(
    ("options", "distance", "gap"),
    [
        ([FuelOption(0, 3.0)], 500.1, (0.0, 500.1)),
        ([FuelOption(0, 3.0), FuelOption(400, 3.0)], 901.0, (400.0, 901.0)),
        ([FuelOption(0, 3.0), FuelOption(600, 3.0)], 700.0, (0.0, 600.0)),
    ],
)
def test_infeasible_trip_reports_the_gap(options: list[FuelOption], distance: float, gap: tuple[float, float]) -> None:
    with pytest.raises(NoFeasibleFuelPlanError) as error:
        solve(options, distance)
    assert (error.value.details["gap_start_mile"], error.value.details["gap_end_mile"]) == gap


def test_cheapest_of_several_stations_at_the_same_mile_is_used() -> None:
    options = [FuelOption(0, 3.0), FuelOption(300, 4.0, 5), FuelOption(300, 3.5, 5), FuelOption(300, 3.9, 5)]
    assert [purchase.option_index for purchase in solve(options, 700)] == [0, 2]


def test_stop_cost_prevents_stops_that_save_little() -> None:
    cheap_later = FuelOption(100, 2.9)
    assert len(solve([FuelOption(0, 3.0), cheap_later], 300)) == 2
    assert len(solve([FuelOption(0, 3.0), FuelOption(100, 2.9, 10.0)], 300)) == 1


@pytest.mark.parametrize("options", [[], [FuelOption(5.0, 3.0)]])
def test_origin_is_required(options: list[FuelOption]) -> None:
    with pytest.raises(ValueError, match="origin"):
        solve(options, 100)


def test_planning_stays_fast_with_many_stations() -> None:
    rng = random.Random(1)  # noqa: S311
    miles = sorted(rng.uniform(1, 3299) for _ in range(1000))
    options = [FuelOption(0.0, 3.5), *(FuelOption(mile, rng.uniform(2.7, 4.8), 10.0) for mile in miles)]
    started = time.perf_counter()
    solve(options, 3300.0)
    assert time.perf_counter() - started < 1.0
