from collections.abc import Sequence
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal

from django.conf import settings

from common.errors import IdenticalLocationsError
from common.geo import Coordinates
from locations.geocoding import Location, resolve_location
from planner.candidates import Candidate, find_candidates
from planner.optimizer import FuelOption, Purchase, plan_fuel
from planner.routing import Route, get_route
from stations.index import Station, get_station_index

CENT = Decimal("0.01")
GALLON_QUANTUM = Decimal("0.001")


@dataclass(frozen=True, slots=True)
class StartingFuel:
    reference_station: Station
    distance_from_start_miles: float
    price_per_gallon: Decimal
    gallons: Decimal
    cost: Decimal


@dataclass(frozen=True, slots=True)
class FuelStop:
    order: int
    station: Station
    route_position: Coordinates
    mile: float
    on_route: bool
    price_per_gallon: Decimal
    gallons: Decimal
    cost: Decimal


@dataclass(frozen=True, slots=True)
class RoutePlan:
    start: Location
    finish: Location
    route: Route
    starting_fuel: StartingFuel
    fuel_stops: tuple[FuelStop, ...]

    @property
    def total_gallons(self) -> Decimal:
        return sum((stop.gallons for stop in self.fuel_stops), self.starting_fuel.gallons)

    @property
    def total_fuel_cost(self) -> Decimal:
        return sum((stop.cost for stop in self.fuel_stops), self.starting_fuel.cost)


def plan_route(*, start: str, finish: str) -> RoutePlan:
    index = get_station_index()
    start_location, finish_location = resolve_location(start), resolve_location(finish)
    if start_location.coordinates == finish_location.coordinates:
        raise IdenticalLocationsError("Start and finish are the same place.", location=start_location.name)
    route = get_route(start_location.coordinates, finish_location.coordinates)
    reference_station, reference_distance = index.cheapest_near(start_location.coordinates, settings.CORRIDOR_MILES)
    candidates = find_candidates(route, index, settings.CORRIDOR_MILES)
    purchases = _optimize(route, reference_station, candidates)

    starting_gallons = _to_gallons(sum(p.gallons for p in purchases if p.option_index == 0))
    return RoutePlan(
        start=start_location,
        finish=finish_location,
        route=route,
        starting_fuel=StartingFuel(
            reference_station=reference_station,
            distance_from_start_miles=reference_distance,
            price_per_gallon=reference_station.price_per_gallon,
            gallons=starting_gallons,
            cost=_cost(starting_gallons, reference_station.price_per_gallon),
        ),
        fuel_stops=_build_stops(route, candidates, purchases),
    )


def _optimize(route: Route, reference_station: Station, candidates: Sequence[Candidate]) -> list[Purchase]:
    origin = FuelOption(mile=0.0, price_per_gallon=float(reference_station.price_per_gallon))
    stops = [
        FuelOption(
            mile=candidate.mile,
            price_per_gallon=float(candidate.station.price_per_gallon),
            stop_cost=candidate.stop_cost(settings.STOP_PENALTY_USD, settings.VEHICLE_MILES_PER_GALLON),
        )
        for candidate in candidates
    ]
    return plan_fuel(
        [origin, *stops],
        route.distance_miles,
        range_miles=settings.VEHICLE_RANGE_MILES - settings.FUEL_RESERVE_MILES,
        miles_per_gallon=settings.VEHICLE_MILES_PER_GALLON,
    )


def _build_stops(route: Route, candidates: Sequence[Candidate], purchases: Sequence[Purchase]) -> tuple[FuelStop, ...]:
    stops = []
    for order, purchase in enumerate((p for p in purchases if p.option_index > 0), start=1):
        candidate = candidates[purchase.option_index - 1]
        gallons = _to_gallons(purchase.gallons)
        stops.append(
            FuelStop(
                order=order,
                station=candidate.station,
                route_position=route.point_at(candidate.mile),
                mile=candidate.mile,
                on_route=candidate.on_route,
                price_per_gallon=candidate.station.price_per_gallon,
                gallons=gallons,
                cost=_cost(gallons, candidate.station.price_per_gallon),
            )
        )
    return tuple(stops)


def _to_gallons(value: float) -> Decimal:
    return Decimal(value).quantize(GALLON_QUANTUM, rounding=ROUND_HALF_UP)


def _cost(gallons: Decimal, price: Decimal) -> Decimal:
    return (gallons * price).quantize(CENT, rounding=ROUND_HALF_UP)
