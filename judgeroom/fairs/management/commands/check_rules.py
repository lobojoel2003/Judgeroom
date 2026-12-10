from django.core.management.base import BaseCommand, CommandError

from judgeroom.rules.engine import rules_dir, validate_all


class Command(BaseCommand):
    help = "Validate every forms rules file in judgeroom/rules/data (used in CI)."

    def handle(self, *args, **options):
        results = validate_all()
        if not results:
            raise CommandError(f"No rules files found in {rules_dir()}")
        failed = False
        for name, error in results.items():
            if error:
                failed = True
                self.stderr.write(self.style.ERROR(f"✗ {error}"))
            else:
                self.stdout.write(self.style.SUCCESS(f"✓ {name}"))
        if failed:
            raise CommandError("Rules validation failed.")
