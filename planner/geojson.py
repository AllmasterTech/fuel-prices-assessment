from typing import Any

import numpy as np
import shapely

from planner.routing import Route

SIMPLIFY_TOLERANCE_DEGREES = 0.001
COORDINATE_DECIMALS = 5


def route_feature(route: Route) -> dict[str, Any]:
    line = shapely.LineString(route.coordinates[:, ::-1])
    simplified = shapely.simplify(line, SIMPLIFY_TOLERANCE_DEGREES, preserve_topology=False)
    coordinates = np.round(shapely.get_coordinates(simplified), COORDINATE_DECIMALS).tolist()
    return {
        "type": "Feature",
        "properties": {},
        "geometry": {"type": "LineString", "coordinates": coordinates},
    }
