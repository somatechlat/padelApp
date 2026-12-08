from decimal import Decimal

from apps.pricing.models import PriceRule


class TariffService:
    """Reads every number it uses out of the database. Nothing is invented here.

    Prices are PER PERSON per hour. The total for a reservation is
    ``per-person rate x players x hours``; the one person who books pays the
    whole amount.
    """

    @staticmethod
    def compute(court, day, duration_minutes, start_time=None, players=1):
        """Total price: per-person hourly rate x players x hours.

        ``players`` defaults to 1 so callers that quote a single share keep
        working; booking code passes the reservation's party size.
        """
        hourly = TariffService.per_person_rate(court, day, start_time)
        hours = Decimal(duration_minutes) / Decimal("60")
        total = hourly * Decimal(players) * hours
        return total.quantize(Decimal("0.01"))

    @staticmethod
    def per_person_rate(court, day, start_time=None):
        """The per-person hourly rate for `court` on `day` at `start_time`.

        A rule that targets this exact court beats a court-wide rule at the
        same priority; otherwise the highest priority wins. With no matching
        rule the court's own base price applies.
        """
        from django.db.models import Case, IntegerField, Value, When

        rules = (
            PriceRule.objects.filter(venue=court.venue, active=True)
            .annotate(
                court_specific=Case(
                    When(court__isnull=False, then=Value(1)),
                    default=Value(0),
                    output_field=IntegerField(),
                )
            )
            .filter(
                models_day_matches(day),
                models_court_matches(court),
                models_type_or_none(court),
                models_time_matches(start_time),
            )
            .order_by("-priority", "-court_specific")
        )
        rule = rules.first()
        if rule is None:
            hourly = Decimal(court.price_base)
        elif rule.price is not None:
            hourly = Decimal(rule.price)
        elif rule.multiplier is not None:
            hourly = Decimal(court.price_base) * Decimal(rule.multiplier)
        else:
            hourly = Decimal(court.price_base)
        return hourly


def models_day_matches(day):
    from django.db.models import Q

    weekday = day.weekday()
    scopes = (
        [PriceRule.Scope.ALL.value, PriceRule.Scope.WEEKEND.value]
        if weekday >= 5
        else [PriceRule.Scope.ALL.value, PriceRule.Scope.WEEKDAYS.value]
    )
    # An explicit day beats the weekday/weekend scope, which only applies to rules
    # that leave day_of_week empty.
    return Q(day_of_week=weekday) | (Q(day_of_week__isnull=True, scope__in=scopes))


def models_time_matches(start_time):
    from django.db.models import Q

    # Rules with no window apply at any hour; rules with a window apply only when the
    # booking starts inside it. The caller passes the booking's start time.
    if start_time is None:
        return Q(start_time__isnull=True, end_time__isnull=True)
    return Q(start_time__isnull=True, end_time__isnull=True) | Q(
        start_time__lte=start_time,
        end_time__gt=start_time,
    )


def models_court_matches(court):
    from django.db.models import Q

    # A rule for this exact court, or a rule left open to every court.
    return Q(court=court) | Q(court__isnull=True)


def models_type_or_none(court):
    from django.db.models import Q

    return Q(court_type=court.court_type) | Q(court_type__isnull=True)
