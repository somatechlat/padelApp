from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("courts", "0006_venue_daily_close_venue_daily_open"),
    ]

    operations = [
        migrations.AlterField(
            model_name="court",
            name="price_base",
            field=models.DecimalField(
                decimal_places=2,
                help_text=(
                    "Precio por persona y hora. Es la tarifa que se aplica "
                    "cuando ninguna banda horaria la cubre."
                ),
                max_digits=8,
                verbose_name="precio base por persona/hora",
            ),
        ),
    ]
