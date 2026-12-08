import csv
from collections import defaultdict
from dataclasses import dataclass, field
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path
from statistics import median

from django.db import transaction

from common.geo import Coordinates
from locations.normalization import city_key
from locations.selectors import get_city_centers
from locations.states import STATE_CODES
from stations.index import get_station_index
from stations.models import FuelStation

PRICE_QUANTUM = Decimal("0.0001")

CsvRow = dict[str, str]


@dataclass(slots=True)
class ImportReport:
    imported: int = 0
    rows_outside_usa: int = 0
    unmatched: list[str] = field(default_factory=list)


def read_rows(path: Path) -> list[CsvRow]:
    with path.open(encoding="utf-8-sig", newline="") as handle:
        return [{key: " ".join(value.split()) for key, value in row.items()} for row in csv.DictReader(handle)]


def build_station(rows: list[CsvRow], center: Coordinates) -> FuelStation:
    first = rows[0]
    price = median({Decimal(row["Retail Price"]) for row in rows})
    return FuelStation(
        opis_id=int(first["OPIS Truckstop ID"]),
        name=first["Truckstop Name"],
        address=first["Address"],
        city=first["City"],
        state=first["State"],
        price_per_gallon=price.quantize(PRICE_QUANTUM, rounding=ROUND_HALF_UP),
        latitude=center.latitude,
        longitude=center.longitude,
    )


def import_stations(path: Path) -> ImportReport:
    report = ImportReport()
    grouped: defaultdict[str, list[CsvRow]] = defaultdict(list)
    for row in read_rows(path):
        if row["State"] in STATE_CODES:
            grouped[row["OPIS Truckstop ID"]].append(row)
        else:
            report.rows_outside_usa += 1

    centers = get_city_centers()
    stations = []
    for rows in grouped.values():
        city, state = rows[0]["City"], rows[0]["State"]
        center = centers.get((city_key(city), state))
        if center is None:
            report.unmatched.append(f"{city}, {state}")
        else:
            stations.append(build_station(rows, center))

    with transaction.atomic():
        FuelStation.objects.all().delete()
        FuelStation.objects.bulk_create(stations, batch_size=1000)
    get_station_index.cache_clear()
    report.imported = len(stations)
    return report
