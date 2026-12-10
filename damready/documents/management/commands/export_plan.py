from __future__ import annotations

from pathlib import Path

from django.core.management.base import BaseCommand, CommandError

from damready.documents.flowchart import flowchart_svg
from damready.documents.pdf import render_field_card_pdf, render_plan_pdf
from damready.plans.models import EmergencyActionPlan


class Command(BaseCommand):
    help = "Write a plan's full EAP PDF, field card PDF and flowchart SVGs to a folder."

    def add_arguments(self, parser):
        parser.add_argument("plan_id", nargs="?", type=int, help="Plan id. Omit with --demo.")
        parser.add_argument("--demo", action="store_true", help="Export the fictional demo plan (see seed_demo).")
        parser.add_argument("--out", default=".", help="Output folder (created if missing).")
        parser.add_argument("--prefix", default="", help="File name prefix, e.g. 'damready-demo-'.")

    def handle(self, *args, plan_id=None, demo=False, out=".", prefix="", **options):
        if demo:
            plan = EmergencyActionPlan.objects.filter(dam__organization__name__endswith="(demo)").first()
        else:
            plan = EmergencyActionPlan.objects.filter(pk=plan_id).first() if plan_id else None
        if plan is None:
            raise CommandError("Plan not found. Give a plan id, or run seed_demo and use --demo.")
        folder = Path(out)
        folder.mkdir(parents=True, exist_ok=True)
        written = []
        for name, content in (
            ("emergency-action-plan.pdf", render_plan_pdf(plan)),
            ("field-card.pdf", render_field_card_pdf(plan)),
        ):
            path = folder / f"{prefix}{name}"
            path.write_bytes(content)
            written.append(path)
        for level in plan.template.level_codes:
            path = folder / f"{prefix}flowchart-{level.lower()}.svg"
            path.write_text(flowchart_svg(plan, level), encoding="utf-8")
            written.append(path)
        for path in written:
            self.stdout.write(str(path))
