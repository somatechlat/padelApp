"""Convert stored rates from whole-court to per-person.

Before this release a booking cost ``court-rate x hours``. It now costs
``per-person rate x players x hours``. A booking made through the published
app (build 13) never sends ``players``, so the API prices it as 4 shares.
Dividing every stored rate by 4 therefore keeps each of those totals exactly
unchanged: the whole-court rate becomes the per-person rate, and four shares
add back up to the same amount.

Only the rate tables change. Historical ``Booking.price`` values were computed
and stored at booking time, so past bookings and revenue reports are untouched.

``multiplier`` is a ratio over the base price, not an amount, so it is
deliberately left alone.

The conversion is reversible so ``migrate pricing 0004`` restores the old
whole-court numbers.
"""

from decimal import Decimal

from django.db import migrations

# The published app books a whole court as four shares, so the whole-court rate
# is four times the per-person rate.
FACTOR = Decimal("4")
CENT = Decimal("0.01")


def _scale(queryset, field, op):
    for obj in queryset:
        value = Decimal(str(getattr(obj, field)))
        setattr(obj, field, (op(value, FACTOR)).quantize(CENT))
        obj.save(update_fields=[field])


def forwards(apps, schema_editor):
    PriceRule = apps.get_model("pricing", "PriceRule")
    Court = apps.get_model("courts", "Court")
    _scale(PriceRule.objects.exclude(price__isnull=True), "price", lambda v, f: v / f)
    _scale(Court.objects.all(), "price_base", lambda v, f: v / f)


def backwards(apps, schema_editor):
    PriceRule = apps.get_model("pricing", "PriceRule")
    Court = apps.get_model("courts", "Court")
    _scale(PriceRule.objects.exclude(price__isnull=True), "price", lambda v, f: v * f)
    _scale(Court.objects.all(), "price_base", lambda v, f: v * f)


class Migration(migrations.Migration):
    dependencies = [
        ("pricing", "0004_pricerule_court"),
        ("courts", "0007_court_price_base_labels"),
    ]

    operations = [
        migrations.RunPython(forwards, backwards),
    ]
