from django.core.management.base import BaseCommand

from damready.upkeep.services import run_upkeep


class Command(BaseCommand):
    help = (
        "Daily upkeep: email yearly contact-confirmation requests, schedule each plan's "
        "drills and tabletop exercises, and send reminders. Safe to run more than once a day."
    )

    def add_arguments(self, parser):
        parser.add_argument("--dry-run", action="store_true", help="Report what is due without sending anything.")

    def handle(self, *args, dry_run=False, **options):
        report = run_upkeep(dry_run=dry_run)
        for note in report.notes:
            self.stdout.write(note)
        if not dry_run:
            self.stdout.write(self.style.SUCCESS(report.summary()))
