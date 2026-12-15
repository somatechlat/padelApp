"""E2: the price suite built on the club's REAL poster ("panfleto").

Fixture — exactly what ``seed_demo.seed_poster_bands`` encodes, per person
per hour:

* Lun–Vie 06:00–08:30 $6 · 09:00–16:30 $5 · 17:00–22:30 $8
* Sáb/Dom 17:00–22:30 $6

Gaps (08:30–09:00, 16:30–17:00 and any hour with no band) fall back to the
court's admin-configured base price and say so in the breakdown.

E1 algorithm under test (see apps/pricing/services.py):
* the reservation is split into 30-minute segments;
* EACH segment is priced by the band that covers its own START time;
* a multi-band booking is the SUM of its segments;
* band windows are half-open [start, end): a segment starting exactly at the
  band's end is NOT in that band.

Mandatory acceptance case: 4 players x 60 min, weekday inside 17:00–22:30
($8/person/hour) = 32.00 exactly.
"""

from datetime import time, timedelta
from decimal import Decimal

import pytest
from django.utils import timezone

from apps.pricing.models import PriceRule
from apps.pricing.services import TariffService

pytestmark = pytest.mark.django_db

BASE_RATE = Decimal("7.50")  # legacy price_base (÷4-migrated), the gap fallback


def _next_weekday(weekday):
    day = timezone.localdate() + timedelta(days=1)
    while day.weekday() != weekday:
        day += timedelta(days=1)
    return day


def _poster_bands(venue):
    """The club poster as PriceRules. Same numbers as seed_demo.seed_poster_bands."""
    bands = [
        ("Manana entre semana", PriceRule.Scope.WEEKDAYS, time(6, 0), time(8, 30), "6.00"),
        ("Valle entre semana", PriceRule.Scope.WEEKDAYS, time(9, 0), time(16, 30), "5.00"),
        ("Noche entre semana", PriceRule.Scope.WEEKDAYS, time(17, 0), time(22, 30), "8.00"),
        ("Noche fin de semana", PriceRule.Scope.WEEKEND, time(17, 0), time(22, 30), "6.00"),
    ]
    for name, scope, start, end, price in bands:
        PriceRule.objects.create(
            venue=venue,
            name=name,
            scope=scope,
            start_time=start,
            end_time=end,
            price=price,
            priority=20,
        )


@pytest.fixture
def venue():
    from apps.courts.models import Venue

    return Venue.objects.create(name="Andes Padel", timezone="America/Guayaquil", currency="USD")


@pytest.fixture
def poster_court(venue):
    from apps.courts.models import Court

    court = Court.objects.create(
        venue=venue, name="Cancha 1", court_type="techada", price_base=str(BASE_RATE)
    )
    _poster_bands(venue)
    return court


class TestAcceptance:
    def test_four_players_one_hour_night_band_is_exactly_32(self, poster_court):
        monday = _next_weekday(0)
        quote = TariffService.quote(poster_court, monday, time(17, 0), 60, players=4)
        assert quote["price"] == Decimal("32.00")
        assert quote["per_person"] == Decimal("8.00")

    def test_acceptance_breakdown_is_two_segments_of_the_night_band(self, poster_court):
        monday = _next_weekday(0)
        quote = TariffService.quote(poster_court, monday, time(17, 0), 60, players=4)
        assert quote["breakdown"] == [
            {
                "segment_start": "17:00",
                "segment_end": "17:30",
                "rate": "8.00",
                "band_name": "Noche entre semana",
            },
            {
                "segment_start": "17:30",
                "segment_end": "18:00",
                "rate": "8.00",
                "band_name": "Noche entre semana",
            },
        ]

    def test_acceptance_holds_at_any_weekday_start_inside_the_band(self, poster_court):
        """$8 x 4 players x 1 h = 32 for every start whose hour stays in the band.

        22:00 + 60 min is NOT that case: it crosses the band end at 22:30 and
        prices half base (see TestMultiBand), so the loop stops at 21:00.
        """
        monday = _next_weekday(0)
        for hour in (17, 18, 19, 20, 21):
            quote = TariffService.quote(poster_court, monday, time(hour, 0), 60, players=4)
            assert quote["price"] == Decimal("32.00"), f"17:00-22:30 band wrong at {hour}:00"


class TestDurations:
    def test_90_minutes_in_one_band(self, poster_court):
        monday = _next_weekday(0)
        quote = TariffService.quote(poster_court, monday, time(17, 0), 90, players=4)
        assert quote["price"] == Decimal("48.00")  # 8 x 4 x 1.5h
        assert len(quote["breakdown"]) == 3
        assert {s["segment_start"] for s in quote["breakdown"]} == {"17:00", "17:30", "18:00"}

    def test_120_minutes_in_one_band(self, poster_court):
        monday = _next_weekday(0)
        quote = TariffService.quote(poster_court, monday, time(17, 0), 120, players=4)
        assert quote["price"] == Decimal("64.00")  # 8 x 4 x 2h
        assert len(quote["breakdown"]) == 4

    def test_30_minutes_is_one_segment(self, poster_court):
        monday = _next_weekday(0)
        quote = TariffService.quote(poster_court, monday, time(17, 0), 30, players=1)
        assert quote["price"] == Decimal("4.00")  # 8 x 1 x 0.5h
        assert len(quote["breakdown"]) == 1


class TestMultiBand:
    def test_crossing_1600_90min_sums_each_segment_band(self, poster_court):
        """16:00 + 90 min: $5 band, gap, $8 band — the sum of its parts."""
        monday = _next_weekday(0)
        quote = TariffService.quote(poster_court, monday, time(16, 0), 90, players=4)
        # 16:00-16:30 $5 -> 10 | 16:30-17:00 gap base 7.50 -> 15 | 17:00-17:30 $8 -> 16
        assert quote["price"] == Decimal("41.00")
        assert [s["band_name"] for s in quote["breakdown"]] == [
            "Valle entre semana",
            "Tarifa base",
            "Noche entre semana",
        ]
        assert [s["rate"] for s in quote["breakdown"]] == ["5.00", "7.50", "8.00"]

    def test_crossing_out_of_the_night_band_at_2200(self, poster_court):
        """22:00 + 60 min crosses the band's END at 22:30: half $8, half base."""
        monday = _next_weekday(0)
        quote = TariffService.quote(poster_court, monday, time(22, 0), 60, players=4)
        assert quote["price"] == Decimal("31.00")  # 8x4x0.5 + 7.5x4x0.5
        assert quote["breakdown"][0]["band_name"] == "Noche entre semana"
        assert quote["breakdown"][1]["band_name"] == "Tarifa base"
        assert quote["breakdown"][1]["segment_start"] == "22:30"


class TestGaps:
    """A gap never produces a silent number: base rate + explicit label."""

    def test_start_inside_gap_1645(self, poster_court):
        monday = _next_weekday(0)
        quote = TariffService.quote(poster_court, monday, time(16, 45), 60, players=4)
        assert quote["price"] == Decimal("31.00")  # base 15 + night 16
        first = quote["breakdown"][0]
        assert first["segment_start"] == "16:45"
        assert first["band_name"] == "Tarifa base"
        assert first["rate"] == "7.50"
        assert quote["breakdown"][1]["band_name"] == "Noche entre semana"

    def test_start_inside_gap_0845(self, poster_court):
        monday = _next_weekday(0)
        quote = TariffService.quote(poster_court, monday, time(8, 45), 60, players=4)
        assert quote["price"] == Decimal("25.00")  # base 15 + valley 10
        assert [s["band_name"] for s in quote["breakdown"]] == [
            "Tarifa base",
            "Valle entre semana",
        ]

    def test_weekend_noon_has_no_band_falls_back_visibly_to_base(self, poster_court):
        """The exact operator complaint made visible: 7.50 x 4 x 1h = 30.00
        (NOT 32), because Saturday noon is a poster gap and the breakdown
        names the base rate instead of inventing a band."""
        saturday = _next_weekday(5)
        quote = TariffService.quote(poster_court, saturday, time(12, 0), 60, players=4)
        assert quote["price"] == Decimal("30.00")
        assert all(s["band_name"] == "Tarifa base" for s in quote["breakdown"])

    def test_every_breakdown_entry_is_complete(self, poster_court):
        monday = _next_weekday(0)
        quote = TariffService.quote(poster_court, monday, time(8, 45), 120, players=4)
        for entry in quote["breakdown"]:
            assert set(entry) == {"segment_start", "segment_end", "rate", "band_name"}
            assert entry["band_name"]
            assert Decimal(entry["rate"]) > 0
            assert entry["segment_start"] < entry["segment_end"] or entry["segment_end"] == "00:00"


class TestBoundaries:
    """Half-open windows [start, end) — decided and documented, not accidental."""

    def test_segment_at_band_start_is_inside(self, poster_court):
        monday = _next_weekday(0)
        assert TariffService.per_person_rate(poster_court, monday, time(9, 0)) == Decimal("5.00")
        assert TariffService.per_person_rate(poster_court, monday, time(17, 0)) == Decimal("8.00")

    def test_segment_at_band_end_is_outside(self, poster_court):
        monday = _next_weekday(0)
        assert TariffService.per_person_rate(poster_court, monday, time(8, 30)) == BASE_RATE
        assert TariffService.per_person_rate(poster_court, monday, time(16, 30)) == BASE_RATE
        assert TariffService.per_person_rate(poster_court, monday, time(22, 30)) == BASE_RATE

    def test_last_minute_inside_the_band(self, poster_court):
        monday = _next_weekday(0)
        assert TariffService.per_person_rate(poster_court, monday, time(8, 29)) == Decimal("6.00")
        assert TariffService.per_person_rate(poster_court, monday, time(22, 29)) == Decimal("8.00")

    def test_booking_starting_at_0830_is_priced_by_segment_starts(self, poster_court):
        """08:30 segment is out of the morning band (end exclusive); 09:00 is valley."""
        monday = _next_weekday(0)
        quote = TariffService.quote(poster_court, monday, time(8, 30), 60, players=4)
        assert quote["price"] == Decimal("25.00")  # base 15 + valley 10
        assert [s["rate"] for s in quote["breakdown"]] == ["7.50", "5.00"]


class TestPlayers:
    @pytest.mark.parametrize("players", [1, 2, 3, 4, 5, 6, 7, 8])
    def test_players_1_to_8_scale_the_total(self, poster_court, players):
        monday = _next_weekday(0)
        quote = TariffService.quote(poster_court, monday, time(17, 0), 60, players=players)
        assert quote["price"] == Decimal("8.00") * players
        assert quote["per_person"] == Decimal("8.00")

    def test_players_assumed_flag_is_reported_not_hidden(self, poster_court):
        monday = _next_weekday(0)
        quote = TariffService.quote(
            poster_court, monday, time(17, 0), 60, players=4, players_assumed=True
        )
        assert quote["players_assumed"] is True
        assert TariffService.quote(poster_court, monday, time(17, 0), 60, players=4)[
            "players_assumed"
        ] is False


class TestWeekendVsWeekday:
    def test_weekday_night_is_8_weekend_night_is_6(self, poster_court):
        monday = _next_weekday(0)
        saturday = _next_weekday(5)
        sunday = _next_weekday(6)
        assert TariffService.quote(poster_court, monday, time(20, 0), 60, players=4)[
            "price"
        ] == Decimal("32.00")
        for weekend_day in (saturday, sunday):
            quote = TariffService.quote(poster_court, weekend_day, time(20, 0), 60, players=4)
            assert quote["price"] == Decimal("24.00")  # 6 x 4 x 1h
            assert quote["breakdown"][0]["band_name"] == "Noche fin de semana"

    def test_weekday_valley_only_on_weekdays(self, poster_court):
        monday = _next_weekday(0)
        saturday = _next_weekday(5)
        assert TariffService.quote(poster_court, monday, time(12, 0), 60, players=4)[
            "price"
        ] == Decimal("20.00")  # 5 x 4
        assert TariffService.quote(poster_court, saturday, time(12, 0), 60, players=4)[
            "price"
        ] == Decimal("30.00")  # base, no weekend band at noon

    def test_all_weekdays_of_the_week_get_the_same_bands(self, poster_court):
        for weekday in range(5):
            day = _next_weekday(weekday)
            assert TariffService.quote(poster_court, day, time(17, 0), 60, players=4)[
                "price"
            ] == Decimal("32.00")


class TestFixtureParity:
    def test_fixture_matches_seed_poster_bands(self, venue):
        """The poster used here must stay identical to seed_demo's encoding."""
        seed_module = pytest.importorskip(
            "apps.common.management.commands.seed_demo",
            reason="seed_demo unavailable (owned by another module)",
        )
        seed_module.seed_poster_bands(venue)
        seeded = {
            r.name: r for r in PriceRule.objects.filter(venue=venue, name__contains="semana")
        }
        expected = {
            "Manana entre semana": (PriceRule.Scope.WEEKDAYS, time(6, 0), time(8, 30), "6.00"),
            "Valle entre semana": (PriceRule.Scope.WEEKDAYS, time(9, 0), time(16, 30), "5.00"),
            "Noche entre semana": (PriceRule.Scope.WEEKDAYS, time(17, 0), time(22, 30), "8.00"),
            "Noche fin de semana": (PriceRule.Scope.WEEKEND, time(17, 0), time(22, 30), "6.00"),
        }
        assert set(seeded) == set(expected)
        for name, (scope, start, end, price) in expected.items():
            rule = seeded[name]
            assert (rule.scope, rule.start_time, rule.end_time, str(rule.price)) == (
                scope,
                start,
                end,
                price,
            )


class TestQuoteConsistency:
    def test_compute_matches_quote_total(self, poster_court):
        monday = _next_weekday(0)
        for start in (time(6, 0), time(8, 45), time(16, 0), time(17, 0), time(22, 0)):
            for duration in (30, 60, 90, 120):
                quote = TariffService.quote(poster_court, monday, start, duration, players=4)
                total = TariffService.compute(
                    poster_court, monday, duration, start, players=4
                )
                assert total == quote["price"]

    def test_no_start_time_still_quotes_without_crashing(self, poster_court):
        """Legacy callers (build 13 flows) may omit the start time."""
        monday = _next_weekday(0)
        quote = TariffService.quote(poster_court, monday, None, 60, players=4)
        # Only window-less rules can match: on the poster that is the base rate.
        assert quote["price"] == Decimal("30.00")
        assert quote["breakdown"][0]["segment_start"] == ""


class TestNoSilentFallbacks:
    """Operator rule 2026-12-15: gaps are priced by admin data or REFUSED.

    A segment no band covers must be priced by the court's admin-configured
    base price (shown in the breakdown as Tarifa base). If that configured
    price does not exist, the quote fails with an explicit error naming the
    segment — never an invented number.
    """

    @pytest.fixture
    def baseless_court(self, venue):
        """A court whose admin price was never configured (price_base 0)."""
        from apps.courts.models import Court

        court = Court.objects.create(
            venue=venue, name="Cancha sin precio", court_type="techada", price_base="0.00"
        )
        _poster_bands(venue)
        return court

    def test_gap_segment_without_configured_price_refuses_naming_the_segment(
        self, baseless_court
    ):
        from apps.pricing.services import PricingConfigurationError

        monday = _next_weekday(0)
        with pytest.raises(PricingConfigurationError) as excinfo:
            # 08:30 + 60 min: the 08:30-09:00 gap first (morning band ends 08:30).
            TariffService.quote(baseless_court, monday, time(8, 30), 60, players=4)
        message = str(excinfo.value)
        assert "08:30-09:00" in message
        assert "Cancha sin precio" in message

    def test_crossing_into_a_gap_refuses_naming_the_gap_segment(self, baseless_court):
        from apps.pricing.services import PricingConfigurationError

        monday = _next_weekday(0)
        with pytest.raises(PricingConfigurationError) as excinfo:
            # 16:00 + 60 min: valley band, then the 16:30-17:00 gap with no price.
            TariffService.quote(baseless_court, monday, time(16, 0), 60, players=4)
        assert "16:30-17:00" in str(excinfo.value)

    def test_bands_covering_every_segment_still_quote_without_base(self, baseless_court):
        monday = _next_weekday(0)
        quote = TariffService.quote(baseless_court, monday, time(17, 0), 60, players=4)
        assert quote["price"] == Decimal("32.00")  # $8 band, no base needed

    def test_multiplier_rule_without_configured_base_refuses(self, venue):
        from apps.courts.models import Court
        from apps.pricing.services import PricingConfigurationError

        court = Court.objects.create(
            venue=venue, name="Cancha sin precio", court_type="techada", price_base="0.00"
        )
        PriceRule.objects.create(
            venue=venue,
            name="Noche x1.5",
            scope=PriceRule.Scope.WEEKDAYS,
            start_time=time(17, 0),
            end_time=time(22, 30),
            multiplier="1.5",
            priority=20,
        )
        monday = _next_weekday(0)
        with pytest.raises(PricingConfigurationError):
            TariffService.quote(court, monday, time(17, 0), 60, players=4)

    def test_configured_base_gap_still_prices_visibly(self, poster_court):
        """With an admin-configured base, gaps quote at that price, labeled."""
        monday = _next_weekday(0)
        quote = TariffService.quote(poster_court, monday, time(8, 30), 60, players=4)
        assert quote["breakdown"][0]["band_name"] == "Tarifa base"
        assert quote["breakdown"][0]["rate"] == "7.50"  # the admin's price_base
