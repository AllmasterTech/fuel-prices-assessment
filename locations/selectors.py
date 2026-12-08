from collections import defaultdict
from statistics import median

from common.geo import Coordinates
from locations.models import PostalPlace
from locations.normalization import city_key


def _center(points: list[tuple[float, float]]) -> Coordinates:
    return Coordinates(median(lat for lat, _ in points), median(lng for _, lng in points))


def get_city(*, city: str, state: str) -> tuple[str, Coordinates] | None:
    rows = list(
        PostalPlace.objects.filter(state=state, city_key=city_key(city)).values_list("city", "latitude", "longitude")
    )
    if not rows:
        return None
    return f"{rows[0][0]}, {state}", _center([(lat, lng) for _, lat, lng in rows])


def get_postal_code(*, postal_code: str) -> tuple[str, Coordinates] | None:
    place = PostalPlace.objects.filter(postal_code=postal_code).first()
    if place is None:
        return None
    return str(place), Coordinates(place.latitude, place.longitude)


def get_city_centers() -> dict[tuple[str, str], Coordinates]:
    points: defaultdict[tuple[str, str], list[tuple[float, float]]] = defaultdict(list)
    for key, state, lat, lng in PostalPlace.objects.values_list("city_key", "state", "latitude", "longitude"):
        points[key, state].append((lat, lng))
    return {place: _center(coordinates) for place, coordinates in points.items()}
