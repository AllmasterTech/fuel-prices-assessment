import zipfile
from decimal import Decimal
from pathlib import Path

import pytest
from django.core.management import CommandError, call_command

from locations.models import PostalPlace
from stations.importer import import_stations
from stations.models import FuelStation

HEADER = "OPIS Truckstop ID,Truckstop Name,Address,City,State,Rack ID,Retail Price\n"
PLACES = (
    "US\t74332\tBig Cabin\tOklahoma\tOK\tCraig\t035\t\t\t36.5\t-95.2\t4\n"
    "US\t53532\tDeforest\tWisconsin\tWI\tDane\t025\t\t\t43.2\t-89.3\t4\n"
    "US\t09001\tAPO AA\t\t\t\t\t\t\t\t\t\n"
)

pytestmark = pytest.mark.django_db


@pytest.fixture
def places(tmp_path: Path) -> None:
    archive = tmp_path / "places.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.writestr("US.txt", PLACES)
    call_command("import_places", path=archive, verbosity=0)


def write_csv(tmp_path: Path, *rows: str) -> Path:
    path = tmp_path / "prices.csv"
    path.write_text(HEADER + "\n".join(rows) + "\n", encoding="utf-8")
    return path


def test_import_places_skips_rows_without_state_or_coordinates(places: None) -> None:
    assert PostalPlace.objects.count() == 2


def test_import_cleans_groups_and_locates_stations(places: None, tmp_path: Path) -> None:
    path = write_csv(
        tmp_path,
        '7,WOODSHED,"I-44, EXIT 283",Big Cabin      ,OK,307,3.00',
        '7,WOODSHED,"I-44, EXIT 283",Big Cabin      ,OK,307,3.00',
        '7,WOODSHED #2,"I-44, EXIT 283",Big Cabin,OK,307,3.10',
        '7,WOODSHED,"I-44, EXIT 283",Big Cabin,OK,307,3.40',
        "8,SPACED NAME,US-51,De Forest,WI,1,3.28733333",
        "9,CANADIAN,HWY 1,Toronto,ON,1,4.00",
        "10,LOST,US-1,Nowhere,TX,1,3.00",
    )
    report = import_stations(path)

    assert (report.imported, report.rows_outside_usa, report.unmatched) == (2, 1, ["Nowhere, TX"])
    woodshed = FuelStation.objects.get(opis_id=7)
    assert (woodshed.city, woodshed.price_per_gallon) == ("Big Cabin", Decimal("3.1000"))
    assert (woodshed.latitude, woodshed.longitude) == (36.5, -95.2)
    assert FuelStation.objects.get(opis_id=8).price_per_gallon == Decimal("3.2873")


def test_import_is_repeatable(places: None, tmp_path: Path) -> None:
    path = write_csv(tmp_path, "7,WOODSHED,I-44,Big Cabin,OK,307,3.00")
    for _ in range(2):
        call_command("import_stations", path=path, verbosity=0)
    assert FuelStation.objects.count() == 1


@pytest.mark.parametrize("command", ["import_places", "import_stations"])
def test_missing_file_is_reported(command: str, tmp_path: Path) -> None:
    with pytest.raises(CommandError, match="File not found"):
        call_command(command, path=tmp_path / "missing")


def test_stations_need_places_first(tmp_path: Path) -> None:
    with pytest.raises(CommandError, match="import_places"):
        call_command("import_stations", path=write_csv(tmp_path))
