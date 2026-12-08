from decimal import Decimal
from typing import Any

from common.geo import METERS_PER_MILE, Coordinates
from common.highways import parse_address_highways
from stations.index import Station

Point = tuple[float, float]


def make_station(opis_id: int, latitude: float, longitude: float, **overrides: Any) -> Station:
    values: dict[str, Any] = {
        "name": f"Station {opis_id}",
        "address": "I-70, EXIT 1",
        "city": "Testville",
        "state": "KS",
        "price_per_gallon": Decimal("3.0000"),
    } | overrides
    return Station(
        opis_id=opis_id,
        coordinates=Coordinates(latitude, longitude),
        highways=parse_address_highways(values["address"], values["state"]),
        **values,
    )


def encode_polyline(points: list[Point]) -> str:
    encoded, previous = [], (0, 0)
    for point in points:
        current = (round(point[0] * 1e5), round(point[1] * 1e5))
        for value, before in zip(current, previous, strict=True):
            delta = value - before
            bits = ~(delta << 1) if delta < 0 else delta << 1
            while bits >= 0x20:
                encoded.append(chr((0x20 | (bits & 0x1F)) + 63))
                bits >>= 5
            encoded.append(chr(bits + 63))
        previous = current
    return "".join(encoded)


def osrm_step(points: list[Point], miles: float, ref: str | None = None) -> dict[str, Any]:
    step: dict[str, Any] = {"geometry": encode_polyline(points), "distance": miles * METERS_PER_MILE}
    return step | ({"ref": ref} if ref else {})


def osrm_payload(*steps: dict[str, Any], hours: float = 10.0) -> dict[str, Any]:
    return {"code": "Ok", "routes": [{"duration": hours * 3600, "legs": [{"steps": list(steps)}]}]}
