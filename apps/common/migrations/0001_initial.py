from django.db import migrations, models


class Migration(migrations.Migration):
    initial = True

    dependencies = []

    operations = [
        migrations.CreateModel(
            name="SiteConfig",
            fields=[
                (
                    "id",
                    models.BigAutoField(
                        auto_created=True, primary_key=True, serialize=False, verbose_name="ID"
                    ),
                ),
                (
                    "booking_durations",
                    models.CharField(
                        default="60,90,120",
                        help_text="Duraciones de reserva en minutos, separadas por comas",
                        max_length=64,
                    ),
                ),
                ("slot_minutes", models.PositiveSmallIntegerField(default=30)),
                ("players_min", models.PositiveSmallIntegerField(default=1)),
                ("players_max", models.PositiveSmallIntegerField(default=8)),
                ("image_max_bytes", models.PositiveIntegerField(default=5242880)),
                ("image_max_px", models.PositiveIntegerField(default=1920)),
                ("image_quality", models.PositiveSmallIntegerField(default=85)),
                ("password_min_length", models.PositiveSmallIntegerField(default=8)),
                ("min_age", models.PositiveSmallIntegerField(default=18)),
                ("consent_version", models.CharField(default="1.0", max_length=16)),
                ("currency_symbol", models.CharField(default="$", max_length=4)),
                ("notify_sales_superadmin", models.BooleanField(default=True)),
                ("notify_sales_dueno", models.BooleanField(default=True)),
                ("notify_sales_gerente", models.BooleanField(default=False)),
                ("notify_sales_recepcionista", models.BooleanField(default=False)),
                ("updated_at", models.DateTimeField(auto_now=True)),
            ],
            options={
                "verbose_name": "configuracion del sitio",
                "verbose_name_plural": "configuracion del sitio",
            },
        ),
    ]
