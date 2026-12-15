from datetime import datetime, time, timedelta
from decimal import Decimal

from django.utils.translation import gettext, gettext_noop

from apps.pricing.models import PriceRule

# Every 30-minute slice of a reservation is priced by the band that slice
# falls into. This MUST equal apps.scheduling.services.SLOT_MINUTES (the size
# of the bookable TimeSlot); it is imported through pricing so the two cannot
# drift apart silently.
SEGMENT_MINUTES = 30

# Per-person hourly rate used when no configured band covers a segment. It is
# the court's own admin-configured base price ("tarifa base por persona/hora",
# visible in Admin > Canchas) and it is always shown in the breakdown — a gap
# in the poster must never produce a silent number. Wrapped at definition time
# (gettext on a bare variable is not extractable), translated at render time.
BASE_BAND_NAME = gettext_noop("Tarifa base")


class PricingConfigurationError(ValueError):
    """A quote was REFUSED: some segment has no admin-configured price.

    There are no silent fallbacks: when neither a band nor the court's own
    base price can price a segment, the quote fails with an explicit error
    that names the segment instead of inventing a number.
    """


class TariffService:
    """Reads every number it uses out of the database. Nothing is invented here.

    Prices are PER PERSON per hour. The total for a reservation is
    ``per-person rate x players x hours``; the one person who books pays the
    whole amount.

    ── E1: per-segment, multi-band pricing ──────────────────────────────────
    ``quote()`` walks the reservation in 30-minute segments and prices EACH
    segment with the band that covers the segment's own START time, so a
    booking that crosses from one band into the next is the sum of its parts
    (multi-band) instead of "all at the start band".

    Band windows (``PriceRule.start_time``/``end_time``) are half-open
    ``[start, end)``:

    * a segment starting exactly AT ``start_time`` is inside the band;
    * a segment starting exactly AT ``end_time`` is NOT — that instant is the
      next band's (or a gap's). E.g. the poster band 06:00–08:30: the 08:30
      segment does not get the $6 rate.

    A segment no band covers is priced at the court's base price per person
    per hour and labeled ``Tarifa base`` in the breakdown, so gaps like
    08:30–09:00 and 16:30–17:00 show exactly what they cost and why.
    """

    @staticmethod
    def quote(court, day, start_time, duration_minutes, players=1, players_assumed=False):
        """Full price quote with a per-segment breakdown.

        Returns ``{price, per_person, players, players_assumed, breakdown}``
        where ``breakdown`` is a list of
        ``{segment_start, segment_end, rate, band_name}`` dicts (``rate`` is
        the per-person hourly rate of that segment). ``players_assumed`` is
        True when the caller did not send a party size and the legacy value
        of 4 shares (published app build 13) was applied.
        """
        players = int(players)
        if players < 1:
            players = 1
        breakdown = []
        total = Decimal("0")
        for seg_start, seg_end, seg_minutes in TariffService._segments(start_time, duration_minutes):
            rule, hourly = TariffService._segment_rate(court, day, seg_start, seg_end)
            band_name = rule.name if rule is not None else gettext(BASE_BAND_NAME)
            total += hourly * Decimal(players) * Decimal(seg_minutes) / Decimal("60")
            breakdown.append(
                {
                    # Empty labels only for a legacy quote sent without a start
                    # time: there is no segment to point at.
                    "segment_start": (
                        seg_start.strftime("%H:%M") if seg_start is not None else ""
                    ),
                    "segment_end": seg_end.strftime("%H:%M") if seg_end is not None else "",
                    "rate": f"{hourly:.2f}",
                    "band_name": band_name,
                }
            )
        price = total.quantize(Decimal("0.01"))
        return {
            "price": price,
            "per_person": (price / Decimal(players)).quantize(Decimal("0.01")),
            "players": players,
            "players_assumed": bool(players_assumed),
            "breakdown": breakdown,
        }

    @staticmethod
    def compute(court, day, duration_minutes, start_time=None, players=1):
        """Total price: per-person hourly rate x players x hours.

        Backward-compatible entry point; the arithmetic is the sum of the
        per-segment bands in ``quote()``. ``players`` defaults to 1 so callers
        that quote a single share keep working; booking code passes the
        reservation's party size.
        """
        return TariffService.quote(court, day, start_time, duration_minutes, players)["price"]

    @staticmethod
    def per_person_rate(court, day, start_time=None):
        """The per-person hourly rate for `court` on `day` at `start_time`."""
        return TariffService._segment_rate(court, day, start_time)[1]

    @staticmethod
    def _segments(start_time, duration_minutes):
        """Split the reservation into 30-minute (or shorter) segments.

        Yields ``(start, end, minutes)`` triples. Each segment starts where
        the previous one ended, so the band is chosen by the segment's own
        start instant. A trailing segment shorter than 30 minutes is priced
        prorated by its fraction of an hour.
        """
        if isinstance(start_time, str):
            start_time = time.fromisoformat(start_time)
        if start_time is None:
            # No start time (legacy "any hour" quotes): one segment for the
            # whole duration, with no time labels. Windowed bands cannot match
            # it — see _segment_rate / models_time_matches.
            return [(None, None, int(duration_minutes))]
        start_dt = datetime.combine(datetime.min, start_time)
        segments = []
        remaining = int(duration_minutes)
        cursor = start_dt
        while remaining > 0:
            step = min(SEGMENT_MINUTES, remaining)
            end_dt = cursor + timedelta(minutes=step)
            segments.append((cursor.time(), end_dt.time(), step))
            cursor = end_dt
            remaining -= step
        return segments

    @staticmethod
    def _segment_rate(court, day, at_time, seg_end=None):
        """(rule, per-person hourly rate) for one segment starting at `at_time`.

        A rule that targets this exact court beats a court-wide rule at the
        same priority; otherwise the highest priority wins. With no matching
        rule the court's own base price applies — the admin-configured
        "tarifa base por persona/hora", never an invented number.

        NO SILENT FALLBACKS: when neither a band nor an admin-configured base
        price can price the segment, this raises ``PricingConfigurationError``
        naming the segment instead of quoting something made up.
        """
        rules = (
            PriceRule.objects.filter(venue=court.venue, active=True)
            .annotate(
                court_specific=_court_specific_annotation(),
            )
            .filter(
                models_day_matches(day),
                models_court_matches(court),
                models_type_or_none(court),
                models_time_matches(at_time),
            )
            .order_by("-priority", "-court_specific")
        )
        rule = rules.first()
        if rule is None:
            return None, TariffService._base_rate(court, at_time, seg_end)
        if rule.price is not None:
            return rule, Decimal(rule.price)
        if rule.multiplier is not None:
            # A multiplier rule scales the court's admin-configured base price;
            # if that base price does not exist, there is nothing to scale.
            return rule, TariffService._base_rate(court, at_time, seg_end) * Decimal(rule.multiplier)
        # Defensive: PriceRule.clean requires price or multiplier; a rule with
        # neither falls back to the court's base price (which may refuse).
        return rule, TariffService._base_rate(court, at_time, seg_end)

    @staticmethod
    def _base_rate(court, at_time, seg_end=None):
        """The court's admin-configured base price, or an explicit refusal.

        ``price_base`` is set by the admin (Admin > Canchas) and is what the
        club charges when no band covers a segment. A missing or non-positive
        value means the segment has NO configured price at all — the quote is
        refused with an error naming the segment (08:30-09:00 style gaps must
        be priced by admin data, never by a legacy default).
        """
        base = getattr(court, "price_base", None)
        if base is not None and Decimal(base) > 0:
            return Decimal(base)
        if at_time is None:
            segment = gettext("toda la reserva")
        elif seg_end is not None:
            segment = f"{at_time:%H:%M}-{seg_end:%H:%M}"
        else:
            segment = f"{at_time:%H:%M}"
        raise PricingConfigurationError(
            gettext(
                "Sin tarifa configurada para el segmento %(segmento)s de la cancha "
                "%(cancha)s: ninguna banda horaria lo cubre y la cancha no tiene "
                "precio base configurado (Admin > Canchas)."
            )
            % {"segmento": segment, "cancha": court.name}
        )


def _court_specific_annotation():
    from django.db.models import Case, IntegerField, Value, When

    return Case(
        When(court__isnull=False, then=Value(1)),
        default=Value(0),
        output_field=IntegerField(),
    )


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

    # Windows are half-open [start, end): a segment starting exactly at
    # `end_time` does NOT belong to the band. Rules with no window apply at any
    # hour; with no start_time at all (legacy quote) only window-less rules can
    # match, so a windowed rule never leaks into an "any hour" quote.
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
