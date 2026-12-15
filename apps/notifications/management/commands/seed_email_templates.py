"""Create the initial EmailTemplate rows from the code defaults (the seed).

Operator rule (NO SILENT FALLBACKS): the code defaults are initial values
only — every (key, language) pair needs a row before its email can be sent.
"""

from django.core.management.base import BaseCommand

from apps.notifications.services import seed_email_templates


class Command(BaseCommand):
    help = (
        "Create the initial EmailTemplate rows from the code defaults. "
        "Idempotent: existing rows (admin edits) are never overwritten."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "keys",
            nargs="*",
            help="Limit the seeding to these template keys (default: all)",
        )

    def handle(self, *args, **options):
        created = seed_email_templates(options["keys"] or None)
        if created:
            listing = ", ".join(f"{key} [{lang}]" for key, lang in created)
            self.stdout.write(self.style.SUCCESS(f"Seeded {len(created)} rows: {listing}"))
        else:
            self.stdout.write("Nothing to seed: every template row already exists.")
