"""Exact minimum-cost fuel planning along a fixed route.

Between two consecutive stops an optimal plan either leaves with a full tank or arrives with an
empty one, so two values per station are enough. Runs in O(n * m) time, where m is the number of
stations within one tank of each other.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from itertools import pairwise
from math import inf

from common.errors import NoFeasibleFuelPlanError

_EPSILON = 1e-9


@dataclass(frozen=True, slots=True)
class FuelOption:
    mile: float
    price_per_gallon: float
    stop_cost: float = 0.0


@dataclass(frozen=True, slots=True)
class Purchase:
    option_index: int
    gallons: float


@dataclass(frozen=True, slots=True)
class _Departure:
    option_index: int
    leaves_full: bool


def plan_fuel(
    options: Sequence[FuelOption], distance_miles: float, *, range_miles: float, miles_per_gallon: float
) -> list[Purchase]:
    """Return the cheapest purchases, starting empty at options[0]. Options must be sorted by mile."""
    if not options or options[0].mile != 0:
        raise ValueError("The first option must be the origin at mile 0.")
    _check_reachable(options, distance_miles, range_miles)
    departures = _solve(options, distance_miles, range_miles, miles_per_gallon)
    return _purchases(options, departures, distance_miles, range_miles, miles_per_gallon)


def _check_reachable(options: Sequence[FuelOption], distance_miles: float, range_miles: float) -> None:
    miles = [option.mile for option in options] + [distance_miles]
    for here, ahead in pairwise(miles):
        if ahead - here > range_miles:
            raise NoFeasibleFuelPlanError(
                f"No fuel station is available between mile {here:.0f} and mile {ahead:.0f}, "
                f"which is beyond the vehicle's {range_miles:.0f}-mile range.",
                gap_start_mile=round(here, 1),
                gap_end_mile=round(ahead, 1),
                range_miles=range_miles,
            )


def _solve(
    options: Sequence[FuelOption], distance_miles: float, range_miles: float, miles_per_gallon: float
) -> list[_Departure]:
    count = len(options)
    miles = [option.mile for option in options] + [distance_miles]
    rates = [option.price_per_gallon / miles_per_gallon for option in options]

    arrive_empty = [0.0] + [inf] * count
    depart_full = [inf] * count
    full_before: list[int | None] = [None] * count
    arrived_via: list[tuple[int | None, int]] = [(None, 0)] * (count + 1)
    window_start = 0

    for here in range(count):
        mile, rate, stop_cost = miles[here], rates[here], options[here].stop_cost

        while mile - miles[window_start] > range_miles:
            window_start += 1
        best = arrive_empty[here] + range_miles * rate + stop_cost
        for previous in range(window_start, here):
            cost = depart_full[previous] + (mile - miles[previous]) * rate + stop_cost
            if cost < best:
                best, full_before[here] = cost, previous
        depart_full[here] = best

        from_empty = arrive_empty[here] + stop_cost
        candidate, best_full, best_previous = window_start, inf, None
        for ahead in range(here + 1, count + 1):
            leg = miles[ahead] - mile
            if leg > range_miles:
                break
            cost = from_empty + leg * rate
            if cost < arrive_empty[ahead]:
                arrive_empty[ahead], arrived_via[ahead] = cost, (None, here)
            # A full tank from an earlier stop must run out by the next one for this top-up to be needed.
            while candidate < here and miles[candidate] <= miles[ahead] - range_miles:
                value = depart_full[candidate] - miles[candidate] * rate
                if value < best_full:
                    best_full, best_previous = value, candidate
                candidate += 1
            if best_previous is not None:
                cost = best_full + (miles[ahead] - range_miles) * rate + stop_cost
                if cost < arrive_empty[ahead]:
                    arrive_empty[ahead], arrived_via[ahead] = cost, (best_previous, here)

    return _backtrack(arrived_via, full_before)


def _backtrack(arrived_via: Sequence[tuple[int | None, int]], full_before: Sequence[int | None]) -> list[_Departure]:
    departures: list[_Departure] = []
    node = len(arrived_via) - 1
    while node:
        previous, last_stop = arrived_via[node]
        departures.append(_Departure(last_stop, leaves_full=False))
        node = last_stop
        while previous is not None:
            departures.append(_Departure(previous, leaves_full=True))
            node, previous = previous, full_before[previous]
    departures.reverse()
    return departures


def _purchases(
    options: Sequence[FuelOption],
    departures: Sequence[_Departure],
    distance_miles: float,
    range_miles: float,
    miles_per_gallon: float,
) -> list[Purchase]:
    stops = [options[departure.option_index].mile for departure in departures] + [distance_miles]
    purchases = []
    tank_miles = 0.0
    for position, departure in enumerate(departures):
        leg = stops[position + 1] - stops[position]
        target = range_miles if departure.leaves_full else leg
        bought = max(0.0, target - tank_miles)
        if bought > _EPSILON:
            purchases.append(Purchase(departure.option_index, bought / miles_per_gallon))
        tank_miles += bought - leg
    return purchases
