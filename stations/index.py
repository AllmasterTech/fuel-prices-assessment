from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal
from functools import lru_cache

import numpy as np
import shapely
from numpy.typing import NDArray

from common.errors import StationDataMissingError
from common.geo import MILES_PER_DEGREE, Coordinates, FloatArray, haversine_miles
from common.highways import parse_address_highways
from stations.models import FuelStation

SEGMENTS_PER_CHUNK = 16


@dataclass(frozen=True, slots=True)
class Station:
    opis_id: int
    name: str
    address: str
    city: str
    state: str
    price_per_gallon: Decimal
    coordinates: Coordinates
    highways: frozenset[str]


@dataclass(frozen=True, slots=True)
class NearbyStation:
    station: Station
    mile: float
    offset_miles: float


class StationIndex:
    def __init__(self, stations: Sequence[Station]) -> None:
        if not stations:
            raise StationDataMissingError("No fuel stations are loaded. Run the import commands first.")
        self._stations = tuple(stations)
        self._latitudes = np.array([s.coordinates.latitude for s in stations])
        self._longitudes = np.array([s.coordinates.longitude for s in stations])
        self._prices = np.array([float(s.price_per_gallon) for s in stations])
        self._tree = shapely.STRtree([shapely.Point(s.coordinates.longitude, s.coordinates.latitude) for s in stations])

    def __len__(self) -> int:
        return len(self._stations)

    def cheapest_near(self, point: Coordinates, radius_miles: float) -> tuple[Station, float]:
        """Cheapest station within radius_miles, or the nearest one when none is that close."""
        distances = haversine_miles(point, self._latitudes, self._longitudes)
        inside = distances <= radius_miles
        if inside.any():
            best = int(np.lexsort((distances, np.where(inside, self._prices, np.inf)))[0])
        else:
            best = int(np.lexsort((self._prices, distances))[0])
        return self._stations[best], float(distances[best])

    def near_route(self, coordinates: FloatArray, miles: FloatArray, radius_miles: float) -> list[NearbyStation]:
        """Stations within radius_miles of a (latitude, longitude) polyline, ordered by route mile."""
        chunks = _chunk_indices(len(coordinates))
        chunk_ids, station_ids = self._candidates(coordinates[chunks], radius_miles)
        if not len(station_ids):
            return []
        offsets, positions = self._project(coordinates, miles, chunks[chunk_ids], station_ids)

        order = np.lexsort((positions, offsets, station_ids))
        unique_ids, first = np.unique(station_ids[order], return_index=True)
        offsets, positions = offsets[order][first], positions[order][first]

        inside = offsets <= radius_miles
        unique_ids, offsets, positions = unique_ids[inside], offsets[inside], positions[inside]
        by_mile = np.lexsort((unique_ids, positions))
        return [
            NearbyStation(self._stations[int(unique_ids[i])], float(positions[i]), float(offsets[i])) for i in by_mile
        ]

    def _candidates(self, chunk_points: FloatArray, radius_miles: float) -> tuple[NDArray[np.intp], NDArray[np.intp]]:
        low, high = chunk_points.min(axis=1), chunk_points.max(axis=1)
        lat_margin = radius_miles / MILES_PER_DEGREE * 1.01
        widest_latitude = np.radians(np.maximum(np.abs(low[:, 0]), np.abs(high[:, 0])) + lat_margin)
        lng_margin = lat_margin / np.cos(widest_latitude)
        boxes = shapely.box(
            low[:, 1] - lng_margin, low[:, 0] - lat_margin, high[:, 1] + lng_margin, high[:, 0] + lat_margin
        )
        chunk_ids, station_ids = self._tree.query(boxes)
        return chunk_ids, station_ids

    def _project(
        self,
        coordinates: FloatArray,
        miles: FloatArray,
        point_ids: NDArray[np.intp],
        station_ids: NDArray[np.intp],
    ) -> tuple[FloatArray, FloatArray]:
        lat = self._latitudes[station_ids][:, None]
        lng = self._longitudes[station_ids][:, None]
        y = (coordinates[point_ids, 0] - lat) * MILES_PER_DEGREE
        x = (coordinates[point_ids, 1] - lng) * MILES_PER_DEGREE * np.cos(np.radians(lat))
        dx, dy = np.diff(x, axis=1), np.diff(y, axis=1)
        length_squared = dx**2 + dy**2
        along = -(x[:, :-1] * dx + y[:, :-1] * dy)
        fraction = np.clip(np.divide(along, length_squared, out=np.zeros_like(dx), where=length_squared > 0), 0, 1)
        distance_squared = (x[:, :-1] + fraction * dx) ** 2 + (y[:, :-1] + fraction * dy) ** 2

        rows = np.arange(len(station_ids))
        best = np.argmin(distance_squared, axis=1)
        start_miles = miles[point_ids]
        positions = start_miles[rows, best] + fraction[rows, best] * np.diff(start_miles, axis=1)[rows, best]
        return np.sqrt(distance_squared[rows, best]), positions


def _chunk_indices(point_count: int) -> NDArray[np.intp]:
    starts = np.arange(0, max(point_count - 1, 1), SEGMENTS_PER_CHUNK)
    indices = starts[:, None] + np.arange(SEGMENTS_PER_CHUNK + 1)
    return np.asarray(np.minimum(indices, point_count - 1), dtype=np.intp)


@lru_cache(maxsize=1)
def get_station_index() -> StationIndex:
    return StationIndex(
        [
            Station(
                opis_id=row.opis_id,
                name=row.name,
                address=row.address,
                city=row.city,
                state=row.state,
                price_per_gallon=row.price_per_gallon,
                coordinates=Coordinates(row.latitude, row.longitude),
                highways=parse_address_highways(row.address, row.state),
            )
            for row in FuelStation.objects.order_by("opis_id")
        ]
    )
