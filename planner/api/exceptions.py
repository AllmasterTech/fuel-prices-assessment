import logging
from typing import Any

from rest_framework import status
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response
from rest_framework.views import exception_handler as drf_exception_handler

from common.errors import (
    IdenticalLocationsError,
    LocationNotFoundError,
    LocationOutsideUSAError,
    NoFeasibleFuelPlanError,
    PlannerError,
    RouteNotFoundError,
    StationDataMissingError,
    UpstreamUnavailableError,
)

logger = logging.getLogger(__name__)

STATUS_BY_ERROR: dict[type[PlannerError], int] = {
    LocationNotFoundError: status.HTTP_400_BAD_REQUEST,
    IdenticalLocationsError: status.HTTP_400_BAD_REQUEST,
    LocationOutsideUSAError: status.HTTP_400_BAD_REQUEST,
    RouteNotFoundError: status.HTTP_422_UNPROCESSABLE_ENTITY,
    NoFeasibleFuelPlanError: status.HTTP_422_UNPROCESSABLE_ENTITY,
    StationDataMissingError: status.HTTP_503_SERVICE_UNAVAILABLE,
    UpstreamUnavailableError: status.HTTP_503_SERVICE_UNAVAILABLE,
}


def exception_handler(exc: Exception, context: dict[str, Any]) -> Response | None:
    if isinstance(exc, PlannerError):
        status_code = STATUS_BY_ERROR.get(type(exc), status.HTTP_500_INTERNAL_SERVER_ERROR)
        if status_code >= status.HTTP_500_INTERNAL_SERVER_ERROR:
            logger.error("%s: %s", exc.code, exc.message)
        return _error_response(status_code, exc.code, exc.message, exc.details)

    response = drf_exception_handler(exc, context)
    if response is None:
        return None
    if isinstance(exc, ValidationError):
        body = _error_body("invalid_request", "The request parameters are invalid.", response.data)
    else:
        code = getattr(exc, "default_code", "error")
        body = _error_body(code, str(response.data.get("detail", exc)), {})
    response.data = body
    return response


def _error_response(status_code: int, code: str, message: str, details: Any) -> Response:
    return Response(_error_body(code, message, details), status=status_code)


def _error_body(code: str, message: str, details: Any) -> dict[str, Any]:
    return {"error": {"code": code, "message": message, "details": details}}
