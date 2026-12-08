from dataclasses import dataclass
from typing import Any

import numpy as np
from django.conf import settings
from django.core.cache import caches

from common.errors import RouteNotFoundError, UpstreamUnavailableError
from common.geo import METERS_PER_MILE, Coordinates, FloatArray
from common.highways import parse_route_highways
from common.http import get_json
from planner.polyline import cumulative_miles, decode_polyline

NO_ROUTE_CODES = frozenset({"NoRoute", "NoSegment"})


@dataclass(frozen=True, slots=True)
class HighwaySection:
    highways: frozenset[str]
    start_mile: float
    end_mile: float


@dataclass(frozen=True, slots=True, eq=False)
class Route:
    coordinates: FloatArray
    miles: FloatArray
    duration_hours: float
    sections: tuple[HighwaySection, ...]

    @property
    def distance_miles(self) -> float:
        return float(self.miles[-1])

    def point_at(self, mile: float) -> Coordinates:
        return Coordinates(
            float(np.interp(mile, self.miles, self.coordinates[:, 0])),
            float(np.interp(mile, self.miles, self.coordinates[:, 1])),
        )


def get_route(start: Coordinates, finish: Coordinates) -> Route:
    path = ";".join(f"{point.longitude:.5f},{point.latitude:.5f}" for point in (start, finish))
    cache = caches["routes"]
    cached: Route | None = cache.get(path)
    if cached is not None:
        return cached
    _, payload = get_json(
        "routing",
        f"{settings.OSRM_BASE_URL}/route/v1/driving/{path}",
        {"overview": "false", "steps": "true", "geometries": "polyline"},
    )
    route = parse_route(payload)
    cache.set(path, route, settings.ROUTE_CACHE_SECONDS)
    return route


def parse_route(payload: Any) -> Route:
    code = payload.get("code") if isinstance(payload, dict) else None
    if code in NO_ROUTE_CODES:
        raise RouteNotFoundError("No driving route exists between these locations.")
    if code != "Ok":
        raise UpstreamUnavailableError("The routing service returned an unexpected response.", service="routing")

    route = payload["routes"][0]
    coordinates, miles, sections = [], [], []
    travelled = 0.0
    for step in (step for leg in route["legs"] for step in leg["steps"]):
        points = decode_polyline(step["geometry"])
        length = step["distance"] / METERS_PER_MILE
        coordinates.append(points)
        miles.append(travelled + _scale_to_length(cumulative_miles(points), length))
        highways = parse_route_highways(step.get("ref") or "")
        if highways:
            sections.append(HighwaySection(highways, travelled, travelled + length))
        travelled += length
    return Route(
        coordinates=np.concatenate(coordinates),
        miles=np.concatenate(miles),
        duration_hours=route["duration"] / 3600,
        sections=tuple(sections),
    )


def _scale_to_length(miles: FloatArray, length: float) -> FloatArray:
    if miles[-1] == 0:
        return np.full_like(miles, length)
    return np.asarray(miles * (length / miles[-1]), dtype=np.float64)
