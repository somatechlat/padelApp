import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("courts", "0006_venue_daily_close_venue_daily_open"),
        ("pricing", "0003_pricerule_end_time_pricerule_price_pricerule_scope_and_more"),
    ]

    operations = [
        migrations.AddField(
            model_name="pricerule",
            name="court",
            field=models.ForeignKey(
                blank=True,
                help_text="Sin seleccionar: la regla aplica a todas las canchas.",
                null=True,
                on_delete=django.db.models.deletion.CASCADE,
                related_name="price_rules",
                to="courts.court",
                verbose_name="cancha",
            ),
        ),
        migrations.AlterField(
            model_name="pricerule",
            name="multiplier",
            field=models.DecimalField(
                decimal_places=3,
                max_digits=6,
                null=True,
                blank=True,
                verbose_name="multiplicador sobre el precio base por persona",
            ),
        ),
        migrations.AlterField(
            model_name="pricerule",
            name="price",
            field=models.DecimalField(
                decimal_places=2,
                max_digits=8,
                null=True,
                blank=True,
                verbose_name="precio por persona/hora",
            ),
        ),
    ]
