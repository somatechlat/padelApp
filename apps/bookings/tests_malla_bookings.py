"""C6/C6c/C7/C8/F8 + the E1 preview contract and C11 config — API level.

What is proven here:

* C8 guest validations (name >= 2, phone required, valid email);
* C6c: an email with an account is LINKED to it, never rewritten; otherwise a
  lightweight guest account is created (unusable password, unverified);
* C7: the channel is one flag or several (whatsapp + llamada together);
* F8: the cancellation policy must be accepted (true) or the API answers 400;
* E1: the preview endpoint returns price + per_person + the 30-min breakdown
  and says so when the 4-share default was assumed;
* C11: `booking_durations()` honours SiteConfig and falls back to (60, 90, 120).
"""

from datetime import time, timedelta
from decimal import Decimal

import pytest
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APIClient

from apps.bookings import config as booking_config
from apps.bookings.config import BookingConfigError
from apps.bookings.models import Booking
from apps.bookings.services import BookingService
from apps.pricing.models import PriceRule

pytestmark = pytest.mark.django_db


def _next_weekday(weekday):
    day = timezone.localdate() + timedelta(days=1)
    while day.weekday() != weekday:
        day += timedelta(days=1)
    return day


@pytest.fixture
def api():
    return APIClient()


@pytest.fixture
def client_user(django_user_model):
    return django_user_model.objects.create_user(
        email="socio@club.com", password="secret123", role="cliente", email_verified=True
    )


@pytest.fixture
def staff_user(django_user_model):
    return django_user_model.objects.create_user(
        email="recepcion@club.com", password="secret123", role="recepcionista", email_verified=True
    )


@pytest.fixture
def court(venue):
    """A real bookable court: priced AND scheduled (08:00-22:00 every day).

    Without CourtSchedule rows `SlotService.generate_day` writes no slots and
    every booking answers "Horario no disponible" — the fixtures mirror what
    `conftest.scheduled_court` does, with this module's price_base.
    """
    from apps.courts.models import Court, CourtSchedule

    court = Court.objects.create(
        venue=venue, name="Cancha 1", court_type="techada", price_base="10.00"
    )
    for weekday in range(7):
        CourtSchedule.objects.create(
            court=court, weekday=weekday, open_time="08:00", close_time="22:00"
        )
    return court


@pytest.fixture
def night_band(venue):
    return PriceRule.objects.create(
        venue=venue,
        name="Noche",
        scope=PriceRule.Scope.WEEKDAYS,
        start_time=time(17, 0),
        end_time=time(22, 30),
        price="8.00",
        priority=20,
    )


def _payload(court, day, start="17:00", duration=60, players=4, **extra):
    data = {
        "court": court.id,
        "date": day.isoformat(),
        "start_time": start,
        "duration_minutes": duration,
        "players": players,
        "policy_accepted": True,
    }
    data.update(extra)
    return data


class TestPolicyAccepted:
    """F8: no booking without an explicit, accepted cancellation policy."""

    def test_create_without_policy_is_400(self, api, client_user, court, night_band):
        day = _next_weekday(0)
        api.force_authenticate(client_user)
        payload = _payload(court, day)
        del payload["policy_accepted"]
        resp = api.post("/api/bookings/", payload, format="json")
        assert resp.status_code == status.HTTP_400_BAD_REQUEST
        assert not Booking.objects.exists()

    def test_create_with_policy_false_is_400(self, api, client_user, court, night_band):
        day = _next_weekday(0)
        api.force_authenticate(client_user)
        resp = api.post(
            "/api/bookings/", _payload(court, day, policy_accepted=False), format="json"
        )
        assert resp.status_code == status.HTTP_400_BAD_REQUEST

    def test_create_with_policy_true_stamps_the_row(self, api, client_user, court, night_band):
        day = _next_weekday(0)
        api.force_authenticate(client_user)
        resp = api.post("/api/bookings/", _payload(court, day), format="json")
        assert resp.status_code == status.HTTP_201_CREATED
        booking = Booking.objects.get()
        assert booking.policy_accepted is True
        assert booking.policy_accepted_at is not None

    def test_admin_manual_booking_marks_policy_accepted_at_counter(self, client_user, court):
        """The counter flow never asks: it is accepted in person (F8)."""
        day = _next_weekday(0)
        booking = BookingService.hold(
            client_user, court, day, time(17, 0), 60, 4, policy_accepted=True
        )
        assert booking.policy_accepted is True
        assert booking.policy_accepted_at is not None


class TestGuestBooking:
    """C6/C8: unregistered player at the counter, at the API level.

    The counter (staff) is who takes the booking, so these calls are
    authenticated as reception; the row still belongs to the guest account.
    """

    def test_guest_payload_creates_unverified_guest_account(
        self, api, staff_user, court, night_band, django_user_model
    ):
        day = _next_weekday(0)
        api.force_authenticate(staff_user)
        resp = api.post(
            "/api/bookings/",
            _payload(
                court,
                day,
                guest={
                    "full_name": "Maria Zambrano",
                    "phone": "0991234567",
                    "email": "maria@example.com",
                },
            ),
            format="json",
        )
        assert resp.status_code == status.HTTP_201_CREATED
        guest = django_user_model.objects.get(email="maria@example.com")
        assert guest.role == "cliente"
        assert guest.email_verified is False
        assert not guest.has_usable_password()  # cannot log in with a password
        booking = Booking.objects.get()
        assert booking.user == guest
        assert booking.guest_name == "Maria Zambrano"
        assert booking.guest_phone == "0991234567"
        assert booking.guest_email == "maria@example.com"

    def test_existing_email_is_linked_not_rewritten(
        self, api, staff_user, court, night_band, django_user_model
    ):
        api.force_authenticate(staff_user)
        existing = django_user_model.objects.create_user(
            email="maria@example.com", password="s3cretPW", role="cliente", email_verified=True
        )
        existing_phone = existing.phone
        day = _next_weekday(0)
        resp = api.post(
            "/api/bookings/",
            _payload(
                court,
                day,
                guest={
                    "full_name": "Nombre Diferente",
                    "phone": "0990000000",
                    "email": "maria@example.com",
                },
            ),
            format="json",
        )
        assert resp.status_code == status.HTTP_201_CREATED
        existing.refresh_from_db()
        assert existing.phone == existing_phone  # untouched
        assert Booking.objects.get().user == existing
        assert not django_user_model.objects.filter(email="maria@example.com").exclude(
            pk=existing.pk
        ).exists()

    @pytest.mark.parametrize(
        "guest,error_part",
        [
            ({"full_name": "A", "phone": "099111", "email": "a@b.com"}, "nombre"),
            ({"full_name": "Ana Lopez", "phone": "", "email": "a@b.com"}, "obligatorio"),
            ({"full_name": "Ana Lopez", "phone": "099111", "email": "no-es-correo"}, "correo"),
        ],
    )
    def test_guest_validations_reject_bad_contact(
        self, api, staff_user, court, night_band, guest, error_part
    ):
        api.force_authenticate(staff_user)
        day = _next_weekday(0)
        resp = api.post("/api/bookings/", _payload(court, day, guest=guest), format="json")
        assert resp.status_code == status.HTTP_400_BAD_REQUEST
        assert not Booking.objects.exists()
        flat = str(resp.data).lower()
        assert error_part in flat

    def test_guest_case_and_spaces_are_normalized(
        self, api, staff_user, court, night_band, django_user_model
    ):
        api.force_authenticate(staff_user)
        day = _next_weekday(0)
        resp = api.post(
            "/api/bookings/",
            _payload(
                court,
                day,
                guest={
                    "full_name": "  Maria   Zambrano ",
                    "phone": " 0991234567 ",
                    "email": "  Maria@Example.COM ",
                },
            ),
            format="json",
        )
        assert resp.status_code == status.HTTP_201_CREATED
        assert django_user_model.objects.filter(email="maria@example.com").exists()
        booking = Booking.objects.get()
        assert booking.guest_name == "Maria Zambrano"
        assert booking.guest_email == "maria@example.com"


class TestChannel:
    """C7: WhatsApp and Llamada are checkboxes; the row keeps every flag."""

    def test_both_channel_flags_are_stored(self, api, client_user, court, night_band):
        day = _next_weekday(0)
        api.force_authenticate(client_user)
        resp = api.post(
            "/api/bookings/", _payload(court, day, channel=["whatsapp", "llamada"]), format="json"
        )
        assert resp.status_code == status.HTTP_201_CREATED
        booking = Booking.objects.get()
        assert booking.channel_flags == ("whatsapp", "llamada")
        assert booking.channel_display == "WhatsApp / Llamada"

    def test_single_channel_flag(self, api, client_user, court, night_band):
        day = _next_weekday(0)
        api.force_authenticate(client_user)
        resp = api.post("/api/bookings/", _payload(court, day, channel="whatsapp"), format="json")
        assert resp.status_code == status.HTTP_201_CREATED
        assert Booking.objects.get().channel_flags == ("whatsapp",)

    def test_unknown_channel_is_rejected(self, api, client_user, court, night_band):
        day = _next_weekday(0)
        api.force_authenticate(client_user)
        resp = api.post("/api/bookings/", _payload(court, day, channel="paloma"), format="json")
        assert resp.status_code == status.HTTP_400_BAD_REQUEST

    def test_api_without_channel_defaults_to_app(self, api, client_user, court, night_band):
        day = _next_weekday(0)
        api.force_authenticate(client_user)
        resp = api.post("/api/bookings/", _payload(court, day), format="json")
        assert resp.status_code == status.HTTP_201_CREATED
        assert Booking.objects.get().channel == "app"

    def test_channel_counts_each_flag(self, api, client_user, court, night_band):
        day = _next_weekday(0)
        api.force_authenticate(client_user)
        api.post(
            "/api/bookings/", _payload(court, day, channel=["whatsapp", "llamada"]), format="json"
        )
        api.post(
            "/api/bookings/",
            _payload(court, day, start="18:00", channel="whatsapp"),
            format="json",
        )
        counts = Booking.channel_counts()
        assert counts["whatsapp"] == 2  # counted in BOTH of the first booking
        assert counts["llamada"] == 1
        assert counts["app"] == 0


class TestPreviewContract:
    """E1: preview answers price + per_person + breakdown (+ assumed flag)."""

    def test_preview_returns_breakdown_of_segments(self, api, client_user, court, night_band):
        api.force_authenticate(client_user)
        day = _next_weekday(0)
        resp = api.post(
            "/api/bookings/preview/",
            {
                "court": court.id,
                "date": day.isoformat(),
                "start_time": "17:00",
                "duration_minutes": 60,
                "players": 4,
            },
            format="json",
        )
        assert resp.status_code == status.HTTP_200_OK
        assert resp.data["price"] == "32.00"
        assert resp.data["per_person"] == "8.00"
        assert resp.data["players_assumed"] is False
        assert len(resp.data["breakdown"]) == 2
        for entry in resp.data["breakdown"]:
            assert set(entry) == {"segment_start", "segment_end", "rate", "band_name"}

    def test_preview_without_players_assumes_4_and_says_so(self, api, client_user, court, night_band):
        api.force_authenticate(client_user)
        day = _next_weekday(0)
        resp = api.post(
            "/api/bookings/preview/",
            {
                "court": court.id,
                "date": day.isoformat(),
                "start_time": "17:00",
                "duration_minutes": 60,
            },
            format="json",
        )
        assert resp.status_code == status.HTTP_200_OK
        assert resp.data["players"] == 4
        assert resp.data["players_assumed"] is True
        assert resp.data["price"] == "32.00"

    def test_preview_price_is_money_string(self, api, client_user, court, night_band):
        api.force_authenticate(client_user)
        day = _next_weekday(0)
        resp = api.post(
            "/api/bookings/preview/",
            {
                "court": court.id,
                "date": day.isoformat(),
                "start_time": "17:00",
                "duration_minutes": 90,
                "players": 2,
            },
            format="json",
        )
        assert resp.status_code == status.HTTP_200_OK
        assert Decimal(resp.data["price"]) == Decimal("24.00")  # 8 x 2 x 1.5h
        assert "." in resp.data["price"]


class TestBookingDurationsConfig:
    """C11 + no-silent-fallbacks: durations come from SiteConfig, or they fail.

    Every value is admin data (``SiteConfig``, Admin > Ajustes). Missing or
    invalid config raises ``BookingConfigError`` at call time — there is no
    invented default anywhere in this layer.
    """

    def test_durations_come_from_the_site_config_row(self):
        from apps.common.models import SiteConfig

        cfg = SiteConfig.load()
        assert booking_config.booking_durations() == tuple(cfg.booking_durations_list)
        assert booking_config.booking_durations() == (60, 90, 120)  # row defaults

    def test_configured_durations_are_honoured(self):
        from apps.common.models import SiteConfig

        cfg = SiteConfig.load()
        cfg.booking_durations = "45,60,90"
        cfg.save()
        assert booking_config.booking_durations() == (45, 60, 90)

    def test_slot_minutes_come_from_the_row(self):
        from apps.common.models import SiteConfig

        cfg = SiteConfig.load()
        assert booking_config.slot_minutes() == int(cfg.slot_minutes) == 30
        cfg.slot_minutes = 15
        cfg.save()
        assert booking_config.slot_minutes() == 15

    def test_empty_durations_raise_no_fallback(self):
        from apps.common.models import SiteConfig

        cfg = SiteConfig.load()
        cfg.booking_durations = ""
        cfg.save()
        with pytest.raises(BookingConfigError):
            booking_config.booking_durations()

    def test_invalid_slot_minutes_raise(self):
        from apps.common.models import SiteConfig

        cfg = SiteConfig.load()
        cfg.slot_minutes = 0
        cfg.save()
        with pytest.raises(BookingConfigError):
            booking_config.slot_minutes()

    def test_unreadable_config_raises_at_call_time(self, monkeypatch):
        def boom():
            raise BookingConfigError("SiteConfig no se puede leer")

        monkeypatch.setattr(booking_config, "site_config", boom)
        with pytest.raises(BookingConfigError):
            booking_config.booking_durations()
        with pytest.raises(BookingConfigError):
            booking_config.slot_minutes()


class TestClubConfigContract:
    """The `config` object of GET /api/club/ — shape is the contract.

    Values are sourced from the admin's ``SiteConfig`` row with NO default
    substitution; if the row cannot be read the endpoint answers 500 rather
    than fabricating a config (operator rule: no silent fallbacks).
    """

    def test_config_object_shape(self, api):
        resp = api.get("/api/club/")
        assert resp.status_code == status.HTTP_200_OK
        config = resp.data["config"]
        assert config["booking_durations"] == [60, 90, 120]
        assert config["slot_minutes"] == 30
        assert config["players"] == {"min": 1, "max": 8}
        assert config["images"] == {"max_bytes": 5242880, "max_px": 1920, "quality": 85}
        assert config["auth"] == {"password_min_length": 8, "min_age": 18}
        assert config["pricing"] == {"currency_symbol": "$"}
        assert config["consent_version"] == "1.0"
        assert set(config["languages"]) == {"es", "en"}

    def test_config_values_follow_the_site_config_row(self, api):
        """What the admin configures is what the app reads — nothing hardcoded."""
        from apps.common.models import SiteConfig

        cfg = SiteConfig.load()
        cfg.booking_durations = "30,60"
        cfg.slot_minutes = 15
        cfg.players_min = 2
        cfg.players_max = 6
        cfg.currency_symbol = "US$"
        cfg.consent_version = "2.1"
        cfg.save()
        config = api.get("/api/club/").data["config"]
        assert config["booking_durations"] == [30, 60]
        assert config["slot_minutes"] == 15
        assert config["players"] == {"min": 2, "max": 6}
        assert config["pricing"] == {"currency_symbol": "US$"}
        assert config["consent_version"] == "2.1"

    def test_unreadable_config_returns_500_not_a_fabricated_config(self, api, monkeypatch):
        def boom():
            raise BookingConfigError("SiteConfig no se puede leer")

        monkeypatch.setattr(booking_config, "site_config", boom)
        api.raise_request_exception = False
        resp = api.get("/api/club/")
        assert resp.status_code == status.HTTP_500_INTERNAL_SERVER_ERROR

    def test_existing_club_fields_keep_working(self, api, venue):
        venue.name = "Andes Padel Club"
        venue.save()
        resp = api.get("/api/club/")
        assert resp.data["name"] == "Andes Padel Club"
        assert "config" in resp.data
