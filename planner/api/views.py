from typing import Any
from urllib.parse import urlencode

from drf_spectacular.utils import extend_schema
from rest_framework.renderers import TemplateHTMLRenderer
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.reverse import reverse
from rest_framework.views import APIView

from planner.api.serializers import RoutePlanQuerySerializer, RoutePlanSerializer
from planner.services import plan_route


def build_plan(request: Request) -> dict[str, Any]:
    query = RoutePlanQuerySerializer(data=request.query_params)
    query.is_valid(raise_exception=True)
    plan = plan_route(**query.validated_data)
    map_url = f"{reverse('route-map', request=request)}?{urlencode(query.validated_data)}"
    return dict(RoutePlanSerializer(plan, context={"map_url": map_url}).data)


class RoutePlanView(APIView):
    @extend_schema(parameters=[RoutePlanQuerySerializer], responses=RoutePlanSerializer, summary="Plan a fuelled route")
    def get(self, request: Request) -> Response:
        return Response(build_plan(request))


@extend_schema(exclude=True)
class RouteMapView(APIView):
    renderer_classes = [TemplateHTMLRenderer]

    def get(self, request: Request) -> Response:
        return Response({"plan": build_plan(request)}, template_name="planner/map.html")
