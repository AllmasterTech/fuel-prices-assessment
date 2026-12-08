from argparse import ArgumentParser
from pathlib import Path
from typing import Any

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from locations.models import PostalPlace
from stations.importer import import_stations


class Command(BaseCommand):
    help = "Load fuel stations and prices from the OPIS CSV. Run import_places first."

    def add_arguments(self, parser: ArgumentParser) -> None:
        parser.add_argument("--path", type=Path, default=settings.DATA_DIR / "fuel-prices.csv")

    def handle(self, *args: Any, **options: Any) -> None:
        path: Path = options["path"]
        if not path.is_file():
            raise CommandError(f"File not found: {path}")
        if not PostalPlace.objects.exists():
            raise CommandError("No places loaded. Run import_places first.")
        report = import_stations(path)
        self.stdout.write(self.style.SUCCESS(f"Imported {report.imported} stations."))
        self.stdout.write(f"Skipped {report.rows_outside_usa} rows outside the USA.")
        for place in report.unmatched:
            self.stdout.write(self.style.WARNING(f"No coordinates for {place}"))
