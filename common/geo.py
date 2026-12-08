from typing import NamedTuple

import numpy as np
from numpy.typing import NDArray

EARTH_RADIUS_MILES = 3958.7613
MILES_PER_DEGREE = float(np.radians(1.0) * EARTH_RADIUS_MILES)
METERS_PER_MILE = 1609.344

FloatArray = NDArray[np.float64]


class Coordinates(NamedTuple):
    latitude: float
    longitude: float


def haversine_miles(origin: Coordinates, latitudes: FloatArray, longitudes: FloatArray) -> FloatArray:
    lat_a, lat_b = np.radians(origin.latitude), np.radians(latitudes)
    half_lat = (lat_b - lat_a) / 2
    half_lng = np.radians(longitudes - origin.longitude) / 2
    chord = np.sin(half_lat) ** 2 + np.cos(lat_a) * np.cos(lat_b) * np.sin(half_lng) ** 2
    return np.asarray(2 * EARTH_RADIUS_MILES * np.arcsin(np.sqrt(chord)), dtype=np.float64)
