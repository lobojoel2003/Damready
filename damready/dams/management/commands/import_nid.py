from __future__ import annotations

import io
import tempfile
from pathlib import Path

import requests
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from damready.dams.nid import import_nid_csv


class Command(BaseCommand):
    help = "Import or refresh dams from a National Inventory of Dams (NID) CSV export."

    def add_arguments(self, parser):
        parser.add_argument("path", nargs="?", help="Path to an NID CSV file. Omit with --download.")
        parser.add_argument(
            "--download",
            action="store_true",
            help="Download the national CSV from DAMREADY_NID_CSV_URL before importing.",
        )
        parser.add_argument(
            "--state",
            action="append",
            default=[],
            help="Only import dams in this state (two-letter code). Repeat for several states.",
        )

    def handle(self, *args, path=None, download=False, state=(), **options):
        states = {s.upper() for s in state} or None
        if download:
            path = self._download()
        if not path:
            raise CommandError("Give a CSV path or use --download.")
        file_path = Path(path)
        if not file_path.exists():
            raise CommandError(f"No such file: {file_path}")
        with file_path.open(encoding="utf-8-sig", errors="replace", newline="") as stream:
            try:
                result = import_nid_csv(stream, states=states)
            except ValueError as exc:
                raise CommandError(str(exc)) from exc
        self.stdout.write(
            self.style.SUCCESS(f"Read {result.rows} rows: imported {result.imported}, skipped {result.skipped}.")
        )

    def _download(self) -> str:
        url = settings.DAMREADY_NID_CSV_URL
        self.stdout.write(f"Downloading {url} ...")
        try:
            response = requests.get(url, stream=True, timeout=120)
            response.raise_for_status()
        except requests.RequestException as exc:
            raise CommandError(f"Download failed: {exc}") from exc
        handle = tempfile.NamedTemporaryFile(prefix="nid-", suffix=".csv", delete=False)  # noqa: SIM115
        with handle:
            for chunk in response.iter_content(chunk_size=io.DEFAULT_BUFFER_SIZE * 64):
                handle.write(chunk)
        return handle.name
