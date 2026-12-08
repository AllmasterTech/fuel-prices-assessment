import csv
import io
import zipfile
from argparse import ArgumentParser
from collections.abc import Iterator
from pathlib import Path
from typing import Any

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from locations.models import PostalPlace
from locations.normalization import city_key
from locations.states import STATE_CODES


def read_places(archive: Path) -> Iterator[PostalPlace]:
    with zipfile.ZipFile(archive) as bundle, bundle.open("US.txt") as raw:
        rows = csv.reader(io.TextIOWrapper(raw, encoding="utf-8"), delimiter="\t", quoting=csv.QUOTE_NONE)
        for row in rows:
            postal_code, city, state, latitude, longitude = row[1], row[2], row[4], row[9], row[10]
            if state in STATE_CODES and latitude and longitude:
                yield PostalPlace(
                    postal_code=postal_code,
                    city=city,
                    city_key=city_key(city),
                    state=state,
                    latitude=float(latitude),
                    longitude=float(longitude),
                )


class Command(BaseCommand):
    help = "Load US cities and ZIP codes from the GeoNames postal archive."

    def add_arguments(self, parser: ArgumentParser) -> None:
        parser.add_argument("--path", type=Path, default=settings.DATA_DIR / "geonames-us-postal.zip")

    def handle(self, *args: Any, **options: Any) -> None:
        path: Path = options["path"]
        if not path.is_file():
            raise CommandError(f"File not found: {path}")
        places = list(read_places(path))
        with transaction.atomic():
            PostalPlace.objects.all().delete()
            PostalPlace.objects.bulk_create(places, batch_size=2000)
        self.stdout.write(self.style.SUCCESS(f"Imported {len(places)} postal places."))
