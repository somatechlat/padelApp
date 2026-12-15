"""Seed the EmailTemplate rows (F5/F6) from the code defaults.

Operator rule (NO SILENT FALLBACKS): the defaults in code are the seed only —
once rows exist they are the source of truth of every email, and a send whose
row is missing fails loudly. So every install must start with rows.
"""

from django.db import migrations


def seed(apps, schema_editor):
    from apps.notifications.services import seed_email_templates

    seed_email_templates()


def unseed(apps, schema_editor):
    EmailTemplate = apps.get_model("notifications", "EmailTemplate")
    EmailTemplate.objects.all().delete()


class Migration(migrations.Migration):
    dependencies = [
        ("notifications", "0002_emailtemplate"),
    ]

    operations = [
        migrations.RunPython(seed, unseed),
    ]
