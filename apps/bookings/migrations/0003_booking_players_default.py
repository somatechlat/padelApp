from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("bookings", "0002_booking_idx_booking_court_date_start_and_more"),
    ]

    operations = [
        migrations.AlterField(
            model_name="booking",
            name="players",
            field=models.PositiveSmallIntegerField(default=1),
        ),
    ]
