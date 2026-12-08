from typing import Any


class PlannerError(Exception):
    code = "planner_error"

    def __init__(self, message: str, **details: Any) -> None:
        super().__init__(message)
        self.message = message
        self.details = details


class LocationNotFoundError(PlannerError):
    code = "location_not_found"


class LocationOutsideUSAError(PlannerError):
    code = "location_outside_usa"


class IdenticalLocationsError(PlannerError):
    code = "identical_locations"


class RouteNotFoundError(PlannerError):
    code = "route_not_found"


class NoFeasibleFuelPlanError(PlannerError):
    code = "no_feasible_fuel_plan"


class UpstreamUnavailableError(PlannerError):
    code = "upstream_unavailable"


class StationDataMissingError(PlannerError):
    code = "station_data_missing"
