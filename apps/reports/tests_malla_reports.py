"""Malla rows H3 (court usage reports) and C10 (bookings per channel).

H3  rental hours per court, hot/cold courts, min/max peaks per time band.
C10 count bookings by channel (App / WhatsApp / Llamada / Mostrador), working
    before and after the ``Booking.channel`` migration and for any of its
    possible shapes (single value, multi-flag CSV, split booleans).
"""

from datetime import datetime, time

import pytest

from apps.bookings.models import Booking
from apps.courts.models import Court, Venue
from apps.reports.services import ReportService

pytestmark = pytest.mark.django_db


@pytest.fixture
def venue():
    return Venue.objects.create(name="Andes Padel", daily_open=time(6, 0), daily_close=time(23, 0))


@pytest.fixture
def user():
    from django.contrib.auth import get_user_model

    return get_user_model().objects.create_user(email="c@test.com", password="pass12345")


@pytest.fixture
def courts(venue):
    return [
        Court.objects.create(venue=venue, name=name, price_base="10.00")
        for name in ("Cancha 1", "Cancha 2")
    ]


def _make_booking(user, court, day, start, duration=60, status=Booking.Status.CONFIRMED):
    start_time = datetime.strptime(start, "%H:%M").time()
    return Booking.objects.create(
        user=user,
        court=court,
        date=day,
        start_time=start_time,
        end_time=time(start_time.hour + duration // 60, start_time.minute),
        duration_minutes=duration,
        players=4,
        price="10.00",
        status=status,
    )


class TestCourtHours:
    def test_hours_are_summed_per_court(self, user, courts):
        day = datetime.strptime("2026-12-10", "%Y-%m-%d").date()
        _make_booking(user, courts[0], day, "10:00", duration=90)
        _make_booking(user, courts[0], day, "18:00", duration=60)
        _make_booking(user, courts[1], day, "10:00", duration=60)

        rows = {row["court"]: row for row in ReportService.court_hours(day, day)}
        assert rows["Cancha 1"]["hours"] == 2.5
        assert rows["Cancha 1"]["bookings"] == 2
        assert rows["Cancha 2"]["hours"] == 1.0

    def test_cancelled_bookings_do_not_rent_the_court(self, user, courts):
        day = datetime.strptime("2026-12-10", "%Y-%m-%d").date()
        _make_booking(user, courts[0], day, "10:00", status=Booking.Status.CANCELLED)
        assert ReportService.court_hours(day, day) == []

    def test_hot_and_cold_courts(self, user, courts):
        day = datetime.strptime("2026-12-10", "%Y-%m-%d").date()
        for hour in (9, 11, 13):
            _make_booking(user, courts[0], day, f"{hour:02d}:00")
        _make_booking(user, courts[1], day, "10:00")

        result = ReportService.hot_cold_courts(day, day)
        assert result["hot"][0]["court"] == "Cancha 1"
        assert result["hot"][0]["hours"] == 3.0
        assert result["cold"][0]["court"] == "Cancha 2"
        assert result["cold"][0]["hours"] == 1.0


class TestBookingPeaks:
    def test_bands_carry_totals_and_the_daily_max_min(self, user, courts):
        day_a = datetime.strptime("2026-12-10", "%Y-%m-%d").date()
        day_b = datetime.strptime("2026-12-11", "%Y-%m-%d").date()
        _make_booking(user, courts[0], day_a, "10:00")
        _make_booking(user, courts[0], day_a, "10:30")
        _make_booking(user, courts[0], day_b, "10:00")
        _make_booking(user, courts[1], day_b, "19:00")

        peaks = ReportService.booking_peaks(day_a, day_b)
        bands = {band["band"]: band for band in peaks["bands"]}
        assert bands["10:00-11:00"]["total"] == 3
        assert bands["10:00-11:00"]["max"] == {"date": day_a, "count": 2}
        assert bands["10:00-11:00"]["min"] == {"date": day_b, "count": 1}
        assert bands["19:00-20:00"]["total"] == 1

    def test_peak_and_quiet_band_extremes(self, user, courts):
        day = datetime.strptime("2026-12-10", "%Y-%m-%d").date()
        _make_booking(user, courts[0], day, "10:00")
        _make_booking(user, courts[0], day, "10:00")

        peaks = ReportService.booking_peaks(day, day)
        assert peaks["peak_band"]["band"] == "10:00-11:00"
        assert peaks["peak_band"]["total"] == 2
        assert peaks["quiet_band"]["total"] == 0

    def test_bands_cover_the_club_day_only(self, user, courts):
        day = datetime.strptime("2026-12-10", "%Y-%m-%d").date()
        peaks = ReportService.booking_peaks(day, day)
        labels = [band["band"] for band in peaks["bands"]]
        assert labels[0].startswith("06:00")
        assert labels[-1].startswith("22:00")
        assert not any(label.startswith("03:00") for label in labels)


class TestBookingsByChannel:
    """C10 — the four channels plus the explicit "sin canal" bucket."""

    def test_counts_every_flag_of_every_booking(self, user, courts):
        day = datetime.strptime("2026-12-10", "%Y-%m-%d").date()
        b1 = _make_booking(user, courts[0], day, "10:00")
        b2 = _make_booking(user, courts[0], day, "11:00")
        b1.channel = "whatsapp,llamada"
        b1.save(update_fields=["channel"])
        b2.channel = "app"
        b2.save(update_fields=["channel"])
        counts = ReportService.bookings_by_channel(Booking.objects.all())
        assert counts == {
            "app": 1,
            "whatsapp": 1,
            "llamada": 1,
            "mostrador": 0,
            "sin_canal": 0,
        }

    def test_a_booking_without_channel_is_sin_canal_not_app(self, user, courts):
        day = datetime.strptime("2026-12-10", "%Y-%m-%d").date()
        booking = _make_booking(user, courts[0], day, "10:00")
        booking.channel = ""
        booking.save(update_fields=["channel"])
        counts = ReportService.bookings_by_channel(Booking.objects.all())
        assert counts["sin_canal"] == 1
        assert counts["app"] == 0, "missing channel must never fold into app"

    def test_an_unknown_channel_value_is_sin_canal(self, user, courts):
        day = datetime.strptime("2026-12-10", "%Y-%m-%d").date()
        booking = _make_booking(user, courts[0], day, "10:00")
        booking.channel = "telegram"
        booking.save(update_fields=["channel"])
        counts = ReportService.bookings_by_channel(Booking.objects.all())
        assert counts["sin_canal"] == 1
        assert sum(counts[key] for key in ("app", "whatsapp", "llamada", "mostrador")) == 0

    def test_model_without_channel_counts_everything_as_sin_canal(self):
        class _Meta:
            @staticmethod
            def get_field(name):
                raise LookupError(name)

        class _QS:
            model = type("_Model", (), {"_meta": _Meta()})

            @staticmethod
            def count():
                return 5

        counts = ReportService.bookings_by_channel(_QS())
        assert counts == {
            "app": 0,
            "whatsapp": 0,
            "llamada": 0,
            "mostrador": 0,
            "sin_canal": 5,
        }

    def test_split_boolean_flags_are_counted(self):
        class _Meta:
            @staticmethod
            def get_field(name):
                if name in ("channel_app", "channel_whatsapp"):
                    return object()
                raise LookupError(name)

        class _QS:
            model = type("_Model", (), {"_meta": _Meta()})

            @staticmethod
            def values_list(*fields):
                assert fields == ("channel_app", "channel_whatsapp")
                return [(True, False), (False, True), (True, True), (False, False)]

        counts = ReportService.bookings_by_channel(_QS())
        assert counts == {
            "app": 2,
            "whatsapp": 2,
            "llamada": 0,
            "mostrador": 0,
            "sin_canal": 1,
        }

    def test_single_value_channel_field(self):
        class _Meta:
            @staticmethod
            def get_field(name):
                if name == "channel":
                    return object()
                raise LookupError(name)

        class _QS:
            model = type("_Model", (), {"_meta": _Meta()})

            @staticmethod
            def values_list(*args, **kwargs):
                assert args == ("channel",)
                return ["app", "mostrador", "whatsapp,llamada", "", "telegram"]

        counts = ReportService.bookings_by_channel(_QS())
        assert counts == {
            "app": 1,
            "whatsapp": 1,
            "llamada": 1,
            "mostrador": 1,
            "sin_canal": 2,
        }
