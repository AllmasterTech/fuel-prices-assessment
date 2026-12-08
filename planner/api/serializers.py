from typing import Any

from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers

from common.geo import Coordinates
from locations.geocoding import Location
from planner.geojson import route_feature
from planner.services import FuelStop, RoutePlan, StartingFuel
from stations.index import Station


class RoutePlanQuerySerializer(serializers.Serializer[Any]):
    start = serializers.CharField(max_length=200, help_text="City and state, ZIP code, address or 'lat,lng'.")
    finish = serializers.CharField(max_length=200, help_text="City and state, ZIP code, address or 'lat,lng'.")


class CoordinatesSerializer(serializers.Serializer[Coordinates]):
    latitude = serializers.FloatField()
    longitude = serializers.FloatField()


class LocationSerializer(serializers.Serializer[Location]):
    query = serializers.CharField()
    name = serializers.CharField()
    coordinates = CoordinatesSerializer()


class StationSerializer(serializers.Serializer[Station]):
    opis_id = serializers.IntegerField()
    name = serializers.CharField()
    address = serializers.CharField()
    city = serializers.CharField()
    state = serializers.CharField()


class StartingFuelSerializer(serializers.Serializer[StartingFuel]):
    reference_station = StationSerializer()
    distance_from_start_miles = serializers.SerializerMethodField()
    price_per_gallon = serializers.DecimalField(max_digits=6, decimal_places=4)
    gallons = serializers.DecimalField(max_digits=10, decimal_places=3)
    cost = serializers.DecimalField(max_digits=10, decimal_places=2)

    def get_distance_from_start_miles(self, fuel: StartingFuel) -> float:
        return round(fuel.distance_from_start_miles, 1)


class FuelStopSerializer(serializers.Serializer[FuelStop]):
    order = serializers.IntegerField()
    station = StationSerializer()
    route_position = CoordinatesSerializer()
    mile = serializers.SerializerMethodField()
    on_route = serializers.BooleanField()
    price_per_gallon = serializers.DecimalField(max_digits=6, decimal_places=4)
    gallons = serializers.DecimalField(max_digits=10, decimal_places=3)
    cost = serializers.DecimalField(max_digits=10, decimal_places=2)

    def get_mile(self, stop: FuelStop) -> float:
        return round(stop.mile, 1)


class SummarySerializer(serializers.Serializer[RoutePlan]):
    distance_miles = serializers.SerializerMethodField()
    duration_hours = serializers.SerializerMethodField()
    fuel_stop_count = serializers.SerializerMethodField()
    total_gallons = serializers.DecimalField(max_digits=10, decimal_places=3)
    total_fuel_cost = serializers.DecimalField(max_digits=10, decimal_places=2)
    currency = serializers.SerializerMethodField()

    def get_distance_miles(self, plan: RoutePlan) -> float:
        return round(plan.route.distance_miles, 1)

    def get_duration_hours(self, plan: RoutePlan) -> float:
        return round(plan.route.duration_hours, 1)

    def get_currency(self, plan: RoutePlan) -> str:
        return "USD"

    def get_fuel_stop_count(self, plan: RoutePlan) -> int:
        return len(plan.fuel_stops)


class RoutePlanSerializer(serializers.Serializer[RoutePlan]):
    start = LocationSerializer()
    finish = LocationSerializer()
    summary = SummarySerializer(source="*")
    starting_fuel = StartingFuelSerializer()
    fuel_stops = FuelStopSerializer(many=True)
    map_url = serializers.SerializerMethodField()
    route = serializers.SerializerMethodField()

    def get_map_url(self, plan: RoutePlan) -> str:
        return str(self.context["map_url"])

    @extend_schema_field(serializers.DictField())
    def get_route(self, plan: RoutePlan) -> dict[str, Any]:
        return route_feature(plan.route)
