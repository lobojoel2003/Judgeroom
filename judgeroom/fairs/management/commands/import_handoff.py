import json
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError

from judgeroom.awards.handoff import HandoffError, import_handoff
from judgeroom.fairs.models import Fair


class Command(BaseCommand):
    help = "Import projects advancing from a lower-level fair's hand-off JSON file."

    def add_arguments(self, parser):
        parser.add_argument("fair", help="Slug of the receiving fair")
        parser.add_argument("path", type=Path, help="Path to handoff.json")

    def handle(self, *args, fair, path, **options):
        try:
            target = Fair.objects.get(slug=fair)
        except Fair.DoesNotExist as exc:
            raise CommandError(f"No fair with slug '{fair}'") from exc
        try:
            data = json.loads(path.read_text(encoding="utf-8-sig"))
            report = import_handoff(target, data)
        except (OSError, ValueError, HandoffError) as exc:
            raise CommandError(str(exc)) from exc
        for project in report.created:
            self.stdout.write(self.style.SUCCESS(f"+ {project.code} {project.title}"))
        for reason in report.skipped:
            self.stdout.write(self.style.WARNING(f"- skipped {reason}"))
        self.stdout.write(f"Imported {len(report.created)} projects into {target.name}.")
