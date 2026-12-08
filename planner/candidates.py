from dataclasses import dataclass

from planner.routing import HighwaySection, Route
from stations.index import NearbyStation, Station, StationIndex


@dataclass(frozen=True, slots=True)
class Candidate:
    station: Station
    mile: float
    offset_miles: float
    on_route: bool

    def stop_cost(self, penalty: float, miles_per_gallon: float) -> float:
        if self.on_route:
            return penalty
        detour_gallons = 2 * self.offset_miles / miles_per_gallon
        return penalty + detour_gallons * float(self.station.price_per_gallon)


def find_candidates(route: Route, index: StationIndex, corridor_miles: float) -> list[Candidate]:
    sections = _sections_by_highway(route)
    return [
        Candidate(
            station=nearby.station,
            mile=nearby.mile,
            offset_miles=nearby.offset_miles,
            on_route=_is_on_route(nearby, sections, corridor_miles),
        )
        for nearby in index.near_route(route.coordinates, route.miles, corridor_miles)
    ]


def _sections_by_highway(route: Route) -> dict[str, list[HighwaySection]]:
    sections: dict[str, list[HighwaySection]] = {}
    for section in route.sections:
        for highway in section.highways:
            sections.setdefault(highway, []).append(section)
    return sections


def _is_on_route(nearby: NearbyStation, sections: dict[str, list[HighwaySection]], tolerance_miles: float) -> bool:
    return any(
        section.start_mile - tolerance_miles <= nearby.mile <= section.end_mile + tolerance_miles
        for highway in nearby.station.highways
        for section in sections.get(highway, ())
    )
