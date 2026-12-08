from datetime import datetime, time, timedelta
from decimal import Decimal

import pytest
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client
from django.utils import timezone

from apps.bookings.models import Booking
from apps.courts.models import Court, PromoBanner, Venue, resolve_i18n
from apps.payments.admin import PaymentAdmin
from apps.payments.models import Payment
from apps.pricing.models import PriceRule
from apps.security.models import AuditLog
from apps.security.services import log_event

pytestmark = pytest.mark.django_db

MINIMAL_PNG = (
    b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
    b"\x08\x02\x00\x00\x00\x90wS\xde\x00\x00\x00\x0cIDATx\x9cc\xf8\x0f\x00"
    b"\x00\x01\x01\x00\x05\x18\xd8N\x00\x00\x00\x00IEND\xaeB`\x82"
)


class TestAdminManualBookingLocksSlots:
    """Manual bookings must lock TimeSlot rows.

    `_action_create_booking` used `Booking.objects.create(...)` directly, so
    `SlotService.available_slots` still reported the time free and a client
    could double-book the same court. These call the service the view now
    uses, so the assertion is about slot state, not the HTTP layer.
    """

    def _day(self):
        return (timezone.now() + timedelta(days=2)).date()

    def _open_court(self, court, day):
        from apps.courts.models import CourtSchedule

        CourtSchedule.objects.get_or_create(
            court=court,
            weekday=day.weekday(),
            defaults={"open_time": "08:00", "close_time": "22:00", "is_active": True},
        )

    def test_manual_booking_marks_timeslot_booked(self, court):
        from django.contrib.auth import get_user_model as gum

        from apps.bookings.services import BookingService
        from apps.scheduling.models import TimeSlot

        User = gum()
        customer = User.objects.create_user(
            email="cust-lock@test.com", password="pass12345", role="cliente"
        )
        day = self._day()
        self._open_court(court, day)

        booking = BookingService.hold(customer, court, day, "10:00", 60)
        BookingService.confirm(booking)

        booked = TimeSlot.objects.filter(court=court, date=day, status=TimeSlot.Status.BOOKED)
        reason = "confirm() left every TimeSlot AVAILABLE — the slot is still open to a client"
        assert booked.exists(), reason

    def test_second_manual_booking_on_taken_slot_is_refused(self, court):
        from django.contrib.auth import get_user_model as gum

        from apps.bookings.services import BookingService

        User = gum()
        first = User.objects.create_user(
            email="cust-first@test.com", password="pass12345", role="cliente"
        )
        second = User.objects.create_user(
            email="cust-second@test.com", password="pass12345", role="cliente"
        )
        day = self._day()
        self._open_court(court, day)
        BookingService.confirm(BookingService.hold(first, court, day, "10:00", 60))

        with pytest.raises(ValueError):
            BookingService.hold(second, court, day, "10:00", 60)


def _png(name="banner.png"):
    return SimpleUploadedFile(name, MINIMAL_PNG, content_type="image/png")


@pytest.fixture
def client():
    return Client()


@pytest.fixture
def venue():
    return Venue.objects.create(name="Andes Padel")


@pytest.fixture
def court(venue):
    return Court.objects.create(venue=venue, name="Cancha 1", price_base="10.00")


@pytest.fixture
def staff_users():
    User = get_user_model()
    recepcionista = User.objects.create_user(
        email="rec@test.com", password="pass12345", role="recepcionista", is_staff=True
    )
    gerente = User.objects.create_user(
        email="gerente@test.com", password="pass12345", role="gerente", is_staff=True
    )
    dueno = User.objects.create_user(
        email="dueno@test.com", password="pass12345", role="dueno", is_staff=True
    )
    superadmin = User.objects.create_user(
        email="super@test.com", password="pass12345", role="superadmin", is_staff=True
    )
    cliente = User.objects.create_user(email="cli@test.com", password="pass12345", role="cliente")
    return {
        "recepcionista": recepcionista,
        "gerente": gerente,
        "dueno": dueno,
        "superadmin": superadmin,
        "cliente": cliente,
    }


@pytest.fixture
def booking(staff_users, court):
    return Booking.objects.create(
        user=staff_users["cliente"],
        court=court,
        date=timezone.localdate(),
        start_time=datetime.strptime("10:00", "%H:%M").time(),
        end_time=datetime.strptime("11:00", "%H:%M").time(),
        duration_minutes=60,
        players=4,
        price="10.00",
        status=Booking.Status.CONFIRMED,
    )


@pytest.fixture
def payment(booking):
    return Payment.objects.create(
        booking=booking,
        user=booking.user,
        method=Payment.Method.CASH,
        amount="10.00",
        status=Payment.Status.CONFIRMED,
    )


@pytest.fixture
def staff_user():
    User = get_user_model()
    return User.objects.create_user(
        email="admin@test.com", password="pass12345", role="dueno", is_staff=True
    )


@pytest.fixture
def banner():
    b = PromoBanner(title_i18n={"es": "Torneo"}, active=True, sort_order=1)
    b.image = _png()
    b.save()
    return b


class TestAuditLog:
    def test_append_only_blocks_update_and_delete(self, staff_users):
        log_event(staff_users["dueno"], "login", "User", staff_users["dueno"].id)
        entry = AuditLog.objects.get()
        entry.created_at = timezone.now()
        with pytest.raises(PermissionError):
            entry.save()
        with pytest.raises(PermissionError):
            entry.delete()

    def test_log_event_creates_entry(self, staff_users):
        log_event(staff_users["dueno"], "booking.cancel", "Booking", "42")
        assert AuditLog.objects.count() == 1
        assert AuditLog.objects.get().action == "booking.cancel"


class TestAdminpanelViews:
    def test_dashboard_requires_login(self, client):
        resp = client.get("/adminpanel/dashboard/")
        assert resp.status_code in (302, 403)

    def test_dashboard_ok_for_staff(self, client, staff_users, booking, payment):
        client.force_login(staff_users["recepcionista"])
        resp = client.get("/adminpanel/dashboard/")
        assert resp.status_code == 200
        assert resp.context["bookings_today"] == 1
        assert resp.context["revenue_today"] is not None

    def test_dashboard_forbidden_for_cliente(self, client, staff_users):
        client.force_login(staff_users["cliente"])
        resp = client.get("/adminpanel/dashboard/")
        assert resp.status_code in (302, 403)

    def test_calendar_renders_rows(self, client, staff_users, court, booking):
        client.force_login(staff_users["dueno"])
        resp = client.get("/adminpanel/calendar/")
        assert resp.status_code == 200
        assert any(resp.context["rows"])

    def test_audit_list_and_filter(self, client, staff_users):
        log_event(staff_users["dueno"], "booking.cancel", "Booking", "1")
        log_event(staff_users["dueno"], "login", "User", "2")
        client.force_login(staff_users["dueno"])
        resp = client.get("/adminpanel/audit/")
        assert resp.status_code == 200
        assert len(resp.context["entries"]) == 2
        resp = client.get("/adminpanel/audit/?action=login")
        assert [e.action for e in resp.context["entries"]] == ["login"]


class TestAdminRBAC:
    @staticmethod
    def _req(user):
        from types import SimpleNamespace

        return SimpleNamespace(user=user)

    def test_recepcionista_cannot_view_financial_admin(self, staff_users):
        admin = PaymentAdmin(Payment, None)
        assert admin.FINANCIAL is True
        assert admin.has_view_permission(self._req(staff_users["recepcionista"])) is False
        assert admin.has_change_permission(self._req(staff_users["recepcionista"])) is False

    def test_dueno_can_view_financial_admin(self, staff_users):
        admin = PaymentAdmin(Payment, None)
        assert admin.has_view_permission(self._req(staff_users["dueno"])) is True
        assert admin.has_change_permission(self._req(staff_users["dueno"])) is True

    def test_payment_changelist_forbidden_for_recepcionista(self, client, staff_users):
        client.force_login(staff_users["recepcionista"])
        resp = client.get("/admin/payments/payment/")
        assert resp.status_code == 403

    def test_payment_changelist_ok_for_dueno(self, client, staff_users):
        client.force_login(staff_users["dueno"])
        resp = client.get("/admin/payments/payment/")
        assert resp.status_code == 200


class TestVenueClubProfile:
    def test_contact_bank_i18n_fields_exist(self, venue):
        venue.phone = "099 267 6842"
        venue.email = "andespadelclub@gmail.com"
        venue.whatsapp_number = "593992676842"
        venue.whatsapp_message = "Hola"
        venue.instagram_url = "https://instagram.com/andespadelec"
        venue.maps_query = "Rodriguez Labandera y Ernesto Alban"
        venue.maps_url = "https://maps.google.com/?q=Andes+Padel"
        venue.bank_name = "Banco Pichincha"
        venue.bank_account_number = "21001234567890"
        venue.bank_account_holder = "Andes Padel S.A."
        venue.bank_account_code = "1799999999"
        venue.bank_extra = "Cuenta corriente"
        venue.home_section_title_i18n = {"es": "Reserva tu cancha", "en": "Book your court"}
        venue.home_greeting_tagline_i18n = {"es": "Bienvenido", "en": "Welcome"}
        venue.save()
        venue.refresh_from_db()
        assert venue.whatsapp_number == "593992676842"
        assert venue.bank_name == "Banco Pichincha"
        assert venue.home_section_title_for("es") == "Reserva tu cancha"
        assert venue.home_section_title_for("en") == "Book your court"

    def test_logo_optional(self, venue):
        assert not venue.logo

    def test_resolve_i18n_fallback(self):
        assert resolve_i18n({"es": "Hola", "en": "Hi"}, "en") == "Hi"
        assert resolve_i18n({"es": "Hola"}, "en") == "Hola"
        assert resolve_i18n({}, "es") == ""
        assert resolve_i18n(None, "es") == ""


class TestPromoBannerModel:
    def test_title_resolution(self, banner):
        assert banner.title_for("es") == "Torneo"
        assert banner.title_for("en") == "Torneo"

    def test_is_visible_now_respects_active_and_window(self, banner):
        assert banner.is_visible_now() is True
        banner.active = False
        assert banner.is_visible_now() is False
        banner.active = True
        banner.starts_at = timezone.now() + timedelta(days=1)
        banner.ends_at = timezone.now() + timedelta(days=2)
        assert banner.is_visible_now() is False
        banner.starts_at = timezone.now() - timedelta(days=1)
        banner.ends_at = timezone.now() + timedelta(days=1)
        assert banner.is_visible_now() is True

    def test_image_required_on_model(self):
        from django.core.exceptions import ValidationError

        b = PromoBanner(title_i18n={"es": "Sin imagen"})
        b.image = None
        with pytest.raises(ValidationError):
            b.save()


class TestSettingsClubAdmin:
    def test_settings_get_renders_club_fields(self, client, staff_user, venue):
        client.force_login(staff_user)
        resp = client.get("/adminpanel/settings/")
        assert resp.status_code == 200
        content = resp.content.decode()
        for name in (
            "address",
            "phone",
            "whatsapp_number",
            "email",
            "instagram_url",
            "bank_name",
            "bank_account_number",
            "bank_account_holder",
            "bank_account_code",
            "bank_extra",
            "home_section_title_es",
            "home_section_title_en",
            "home_greeting_tagline_es",
            "home_greeting_tagline_en",
        ):
            assert f'name="{name}"' in content, f"settings.html missing field {name}"

    def test_update_club_persists_contact_bank_i18n(self, client, staff_user, venue):
        client.force_login(staff_user)
        resp = client.post(
            "/adminpanel/settings/",
            {
                "action": "update_club",
                "name": "Andes Padel Club",
                "address": "Rodriguez Labandera y Ernesto Alban, Ambato",
                "maps_query": "Andes Padel Ambato",
                "maps_url": "https://maps.google.com/?q=Andes",
                "phone": "099 267 6842",
                "email": "andespadelclub@gmail.com",
                "whatsapp_number": "593992676842",
                "whatsapp_message": "Hola, quiero reservar",
                "instagram_url": "https://instagram.com/andespadelec",
                "bank_name": "Banco Pichincha",
                "bank_account_number": "21001234567890",
                "bank_account_holder": "Andes Padel S.A.",
                "bank_account_code": "1799999999",
                "bank_extra": "Cuenta corriente",
                "home_section_title_es": "Reserva tu cancha",
                "home_section_title_en": "Book your court",
                "home_greeting_tagline_es": "Bienvenido",
                "home_greeting_tagline_en": "Welcome",
            },
        )
        assert resp.status_code == 302
        venue.refresh_from_db()
        assert venue.whatsapp_number == "593992676842"
        assert venue.instagram_url == "https://instagram.com/andespadelec"
        assert venue.bank_account_number == "21001234567890"
        assert venue.home_section_title_for("es") == "Reserva tu cancha"
        assert venue.home_greeting_tagline_for("en") == "Welcome"
        assert AuditLog.objects.filter(action="admin.club_update").exists()

    def test_update_club_logo_upload_and_remove(self, client, staff_user, venue):
        client.force_login(staff_user)
        resp = client.post(
            "/adminpanel/settings/",
            {"action": "update_club", "logo": _png("logo.png")},
        )
        assert resp.status_code == 302
        venue.refresh_from_db()
        assert venue.logo
        resp = client.post(
            "/adminpanel/settings/",
            {"action": "update_club", "remove_logo": "1"},
        )
        venue.refresh_from_db()
        assert not venue.logo

    def test_update_club_strips_empty_i18n(self, client, staff_user, venue):
        client.force_login(staff_user)
        client.post(
            "/adminpanel/settings/",
            {
                "action": "update_club",
                "home_section_title_es": "Reserva tu cancha",
                "home_section_title_en": "   ",
                "home_greeting_tagline_es": "Hola",
                "home_greeting_tagline_en": "",
            },
        )
        venue.refresh_from_db()
        assert venue.home_section_title_i18n == {"es": "Reserva tu cancha"}
        assert venue.home_greeting_tagline_i18n == {"es": "Hola"}


class TestTariffAdmin:
    """Every number a price band carries is typed by the operator into this form.

    The CRUD moved from Ajustes to /adminpanel/tariffs/ (per-court bands).
    """

    def _band(self, **overrides):
        payload = {
            "action": "create_pricerule",
            "name": "Franja noche",
            "court": "",
            "zone": "pico",
            "scope": "weekdays",
            "day_of_week": "",
            "court_type": "",
            "start_time": "17:00",
            "end_time": "23:00",
            "price": "32.00",
            "multiplier": "",
            "priority": "20",
        }
        payload.update(overrides)
        return payload

    def test_tariffs_renders_band_fields(self, client, staff_user, venue):
        client.force_login(staff_user)
        content = client.get("/adminpanel/tariffs/").content.decode()
        for name in (
            'name="start_time"',
            'name="end_time"',
            'name="price"',
            'name="scope"',
            'name="day_of_week"',
            'name="court"',
        ):
            assert name in content, f"tariffs.html missing field {name}"

    def test_settings_no_longer_edits_price_rules(self, client, staff_user, venue):
        """The CRUD lives in Tarifas now; Ajustes keeps bank details and policies."""
        client.force_login(staff_user)
        content = client.get("/adminpanel/settings/").content.decode()
        assert "create_pricerule" not in content
        assert "openEditPriceRule" not in content

    def test_tariffs_lists_price_rule_rows(self, client, staff_user, venue, court):
        """Renders a real row of each flavour; a bad filter here is a 500 in the panel."""
        PriceRule.objects.create(
            venue=venue,
            name="Por precio",
            zone="pico",
            scope="weekdays",
            start_time=time(17, 0),
            end_time=time(23, 0),
            price="32.00",
        )
        PriceRule.objects.create(venue=venue, name="Por multiplicador", multiplier="1.50")
        PriceRule.objects.create(venue=venue, name="De Cancha 1", court=court, price="9.00")
        client.force_login(staff_user)
        resp = client.get("/adminpanel/tariffs/")
        assert resp.status_code == 200
        content = resp.content.decode()
        assert "Por precio" in content
        assert "Por multiplicador" in content
        assert "De Cancha 1" in content
        assert "32.00" in content
        assert "x1.5" in content
        assert "17:00 – 23:00" in content
        assert "Entre semana" in content
        assert "Todo el día" in content
        assert "openEditPriceRule(" in content

    def test_create_band_with_absolute_price(self, client, staff_user, venue):
        client.force_login(staff_user)
        resp = client.post("/adminpanel/tariffs/", self._band())
        assert resp.status_code == 302
        rule = PriceRule.objects.get(name="Franja noche")
        assert rule.price == Decimal("32.00")
        assert rule.multiplier is None
        assert rule.start_time == time(17, 0)
        assert rule.end_time == time(23, 0)
        assert rule.scope == "weekdays"
        assert rule.court_id is None
        assert AuditLog.objects.filter(action="admin.pricerule_create").exists()

    def test_create_band_for_one_court(self, client, staff_user, venue, court):
        client.force_login(staff_user)
        resp = client.post("/adminpanel/tariffs/", self._band(court=str(court.id)))
        assert resp.status_code == 302
        rule = PriceRule.objects.get(name="Franja noche")
        assert rule.court == court

    def test_create_band_with_multiplier_and_no_window(self, client, staff_user, venue):
        client.force_login(staff_user)
        resp = client.post(
            "/adminpanel/tariffs/",
            self._band(
                name="Todo el día",
                scope="all",
                start_time="",
                end_time="",
                price="",
                multiplier="1.50",
            ),
        )
        assert resp.status_code == 302
        rule = PriceRule.objects.get(name="Todo el día")
        assert rule.multiplier == Decimal("1.50")
        assert rule.price is None
        assert rule.start_time is None
        assert rule.end_time is None

    def test_price_and_multiplier_together_are_rejected(self, client, staff_user, venue):
        client.force_login(staff_user)
        client.post("/adminpanel/tariffs/", self._band(multiplier="1.50"))
        assert not PriceRule.objects.exists()

    def test_neither_price_nor_multiplier_is_rejected(self, client, staff_user, venue):
        client.force_login(staff_user)
        client.post("/adminpanel/tariffs/", self._band(price="", multiplier=""))
        assert not PriceRule.objects.exists()

    def test_half_a_window_is_rejected(self, client, staff_user, venue):
        client.force_login(staff_user)
        client.post("/adminpanel/tariffs/", self._band(end_time=""))
        assert not PriceRule.objects.exists()

    def test_end_before_start_is_rejected(self, client, staff_user, venue):
        client.force_login(staff_user)
        client.post("/adminpanel/tariffs/", self._band(start_time="23:00", end_time="17:00"))
        assert not PriceRule.objects.exists()

    def test_unparseable_price_is_rejected(self, client, staff_user, venue):
        client.force_login(staff_user)
        client.post("/adminpanel/tariffs/", self._band(price="treinta"))
        assert not PriceRule.objects.exists()

    def test_negative_price_is_rejected(self, client, staff_user, venue):
        client.force_login(staff_user)
        client.post("/adminpanel/tariffs/", self._band(price="-5.00"))
        assert not PriceRule.objects.exists()

    def test_missing_name_is_rejected(self, client, staff_user, venue):
        client.force_login(staff_user)
        client.post("/adminpanel/tariffs/", self._band(name="   "))
        assert not PriceRule.objects.exists()

    def test_overlapping_band_for_the_same_court_and_days_is_rejected(
        self, client, staff_user, venue, court
    ):
        client.force_login(staff_user)
        client.post("/adminpanel/tariffs/", self._band(court=str(court.id)))
        client.post(
            "/adminpanel/tariffs/",
            self._band(name="Traslapada", court=str(court.id), start_time="18:00", end_time="22:00"),
        )
        assert PriceRule.objects.count() == 1  # only the first band exists

    def test_same_hours_on_a_different_day_selection_are_allowed(
        self, client, staff_user, venue, court
    ):
        client.force_login(staff_user)
        client.post("/adminpanel/tariffs/", self._band(court=str(court.id)))
        client.post(
            "/adminpanel/tariffs/",
            self._band(name="Los lunes", court=str(court.id), day_of_week="0"),
        )
        assert PriceRule.objects.count() == 2

    def test_overlapping_band_on_another_court_is_allowed(
        self, client, staff_user, venue, court
    ):
        from apps.courts.models import Court

        other = Court.objects.create(venue=venue, name="Cancha 2", price_base="10.00")
        client.force_login(staff_user)
        client.post("/adminpanel/tariffs/", self._band(court=str(court.id)))
        client.post("/adminpanel/tariffs/", self._band(name="Otra", court=str(other.id)))
        assert PriceRule.objects.count() == 2

    def test_toggle_activates_and_deactivates(self, client, staff_user, venue):
        client.force_login(staff_user)
        client.post("/adminpanel/tariffs/", self._band())
        rule = PriceRule.objects.get(name="Franja noche")
        client.post("/adminpanel/tariffs/", {"action": "toggle_pricerule", "pricerule_id": rule.id})
        rule.refresh_from_db()
        assert rule.active is False
        client.post("/adminpanel/tariffs/", {"action": "toggle_pricerule", "pricerule_id": rule.id})
        rule.refresh_from_db()
        assert rule.active is True

    def test_edit_updates_the_band(self, client, staff_user, venue):
        client.force_login(staff_user)
        client.post("/adminpanel/tariffs/", self._band())
        rule = PriceRule.objects.get(name="Franja noche")
        resp = client.post(
            "/adminpanel/tariffs/",
            self._band(
                action="edit_pricerule",
                pricerule_id=str(rule.id),
                name="Franja noche",
                scope="weekend",
                start_time="18:00",
                end_time="23:00",
                price="45.00",
            ),
        )
        assert resp.status_code == 302
        rule.refresh_from_db()
        assert rule.price == Decimal("45.00")
        assert rule.start_time == time(18, 0)
        assert rule.scope == "weekend"
        assert AuditLog.objects.filter(action="admin.pricerule_edit").exists()

    def test_delete_removes_the_band(self, client, staff_user, venue):
        client.force_login(staff_user)
        client.post("/adminpanel/tariffs/", self._band())
        rule = PriceRule.objects.get(name="Franja noche")
        resp = client.post(
            "/adminpanel/tariffs/", {"action": "delete_pricerule", "pricerule_id": rule.id}
        )
        assert resp.status_code == 302
        assert not PriceRule.objects.exists()
        assert AuditLog.objects.filter(action="admin.pricerule_delete").exists()

    def test_recepcionista_cannot_open_tariffs(self, client, staff_users, venue):
        """Pricing is owner-only: FinanceRequiredMixin = dueno/superadmin."""
        client.force_login(staff_users["recepcionista"])
        assert client.get("/adminpanel/tariffs/").status_code == 403

    def test_recepcionista_cannot_create_a_band(self, client, staff_users, venue):
        client.force_login(staff_users["recepcionista"])
        resp = client.post("/adminpanel/tariffs/", self._band())
        assert resp.status_code == 403
        assert not PriceRule.objects.exists()


class TestBannersAdminCRUD:
    def test_banners_page_requires_staff(self, client):
        resp = client.get("/adminpanel/banners/")
        assert resp.status_code in (302, 403)

    def test_banners_get_lists_and_fields(self, client, staff_user, banner):
        client.force_login(staff_user)
        resp = client.get("/adminpanel/banners/")
        assert resp.status_code == 200
        content = resp.content.decode()
        for name in (
            "image",
            "title_es",
            "title_en",
            "subtitle_es",
            "link_type",
            "link_url",
            "sort_order",
            "starts_at",
            "ends_at",
            "active",
            "remove_image",
        ):
            assert f'name="{name}"' in content, f"banners.html missing field {name}"
        for action in (
            "create_banner",
            "edit_banner",
            "toggle_banner",
            "move_banner",
            "delete_banner",
        ):
            assert f'value="{action}"' in content, f"banners.html missing action {action}"

    def test_create_banner_requires_image(self, client, staff_user):
        client.force_login(staff_user)
        resp = client.post(
            "/adminpanel/banners/",
            {"action": "create_banner", "title_es": "Sin imagen"},
        )
        assert resp.status_code == 302
        assert PromoBanner.objects.count() == 0

    def test_create_banner_with_image(self, client, staff_user):
        client.force_login(staff_user)
        resp = client.post(
            "/adminpanel/banners/",
            {
                "action": "create_banner",
                "image": _png(),
                "title_es": "Torneo de Verano",
                "title_en": "Summer Open",
                "subtitle_es": "Inscribete",
                "link_type": "url",
                "link_url": "https://example.com/evento",
                "sort_order": "3",
                "active": "on",
            },
        )
        assert resp.status_code == 302
        b = PromoBanner.objects.get()
        assert b.title_i18n == {"es": "Torneo de Verano", "en": "Summer Open"}
        assert b.subtitle_i18n == {"es": "Inscribete"}
        assert b.link_type == "url"
        assert b.active is True
        assert b.sort_order == 3
        assert b.image
        assert AuditLog.objects.filter(action="admin.banner_create").exists()

    def test_edit_banner_updates_fields(self, client, staff_user, banner):
        client.force_login(staff_user)
        resp = client.post(
            "/adminpanel/banners/",
            {
                "action": "edit_banner",
                "banner_id": str(banner.id),
                "title_es": "Titulo Editado",
                "title_en": "Edited",
                "link_type": "whatsapp",
                "link_url": "https://wa.me/593992676842",
                "sort_order": "7",
            },
        )
        assert resp.status_code == 302
        banner.refresh_from_db()
        assert banner.title_for("es") == "Titulo Editado"
        assert banner.link_type == "whatsapp"
        assert banner.sort_order == 7

    def test_edit_banner_image_upload_and_remove(self, client, staff_user, banner):
        client.force_login(staff_user)
        old_name = banner.image.name
        resp = client.post(
            "/adminpanel/banners/",
            {
                "action": "edit_banner",
                "banner_id": str(banner.id),
                "image": _png("nueva.png"),
            },
        )
        assert resp.status_code == 302
        banner.refresh_from_db()
        assert banner.image
        assert banner.image.name != old_name

        client.post(
            "/adminpanel/banners/",
            {
                "action": "edit_banner",
                "banner_id": str(banner.id),
                "remove_image": "1",
            },
        )
        banner.refresh_from_db()
        assert not banner.image

    def test_toggle_banner(self, client, staff_user, banner):
        client.force_login(staff_user)
        assert banner.active is True
        client.post(
            "/adminpanel/banners/",
            {"action": "toggle_banner", "banner_id": str(banner.id)},
        )
        banner.refresh_from_db()
        assert banner.active is False
        client.post(
            "/adminpanel/banners/",
            {"action": "toggle_banner", "banner_id": str(banner.id)},
        )
        banner.refresh_from_db()
        assert banner.active is True

    def test_move_banner_reorders(self, client, staff_user, banner):
        client.force_login(staff_user)
        client.post(
            "/adminpanel/banners/",
            {
                "action": "move_banner",
                "banner_id": str(banner.id),
                "direction": "up",
            },
        )
        banner.refresh_from_db()
        assert banner.sort_order == 0

    def test_delete_banner(self, client, staff_user, banner):
        client.force_login(staff_user)
        bid = banner.id
        resp = client.post(
            "/adminpanel/banners/",
            {"action": "delete_banner", "banner_id": str(bid)},
        )
        assert resp.status_code == 302
        assert not PromoBanner.objects.filter(id=bid).exists()
        assert AuditLog.objects.filter(action="admin.banner_delete").exists()

    def test_invalid_dates_rejected(self, client, staff_user):
        client.force_login(staff_user)
        resp = client.post(
            "/adminpanel/banners/",
            {
                "action": "create_banner",
                "image": _png(),
                "title_es": "Fechas malas",
                "starts_at": "not-a-date",
            },
        )
        assert resp.status_code == 302
        assert PromoBanner.objects.count() == 0


class TestAdminPanelRoleScoping:
    """RBAC on the custom admin panel: recepcionista is operational-only."""

    def test_recepcionista_cannot_refund(self, client, staff_users, payment):
        client.force_login(staff_users["recepcionista"])
        resp = client.post(
            "/adminpanel/payments/",
            {"action": "refund", "payment_id": str(payment.id)},
        )
        assert resp.status_code == 403
        payment.refresh_from_db()
        assert payment.status != Payment.Status.REFUNDED

    def test_recepcionista_can_confirm_transfer(self, client, staff_users, payment):
        # Front-desk: receptionists verify the receipt at the counter.
        payment.status = Payment.Status.PENDING_TRANSFER
        payment.method = Payment.Method.TRANSFER
        payment.save(update_fields=["status", "method"])
        client.force_login(staff_users["recepcionista"])
        resp = client.post(
            "/adminpanel/payments/",
            {"action": "confirm_transfer", "payment_id": str(payment.id)},
        )
        assert resp.status_code == 302
        payment.refresh_from_db()
        assert payment.status == Payment.Status.CAPTURED

    def test_recepcionista_can_reject_transfer(self, client, staff_users, payment):
        payment.status = Payment.Status.PENDING_TRANSFER
        payment.method = Payment.Method.TRANSFER
        payment.save(update_fields=["status", "method"])
        client.force_login(staff_users["recepcionista"])
        resp = client.post(
            "/adminpanel/payments/",
            {
                "action": "reject_transfer",
                "payment_id": str(payment.id),
                "rejection_reason": "Comprobante ilegible",
            },
        )
        assert resp.status_code == 302
        payment.refresh_from_db()
        assert payment.status == Payment.Status.FAILED
        assert payment.rejection_reason == "Comprobante ilegible"

    def test_recepcionista_cannot_change_status(self, client, staff_users):
        client.force_login(staff_users["recepcionista"])
        target = staff_users["cliente"]
        resp = client.post(
            "/adminpanel/users/",
            {"action": "change_status", "user_id": str(target.id), "status": "suspended"},
        )
        assert resp.status_code == 403
        target.refresh_from_db()
        assert target.status != "suspended"

    def test_gerente_can_change_status(self, client, staff_users):
        client.force_login(staff_users["gerente"])
        target = staff_users["cliente"]
        resp = client.post(
            "/adminpanel/users/",
            {"action": "change_status", "user_id": str(target.id), "status": "suspended"},
        )
        assert resp.status_code == 302
        target.refresh_from_db()
        assert target.status == "suspended"
        # Suspending must also flip is_active so outstanding JWTs die.
        assert target.is_active is False

    def test_reactivate_restores_is_active(self, client, staff_users):
        from apps.users.services import set_user_status

        client.force_login(staff_users["gerente"])
        target = staff_users["cliente"]
        set_user_status(target, "suspended")
        resp = client.post(
            "/adminpanel/users/",
            {"action": "change_status", "user_id": str(target.id), "status": "active"},
        )
        assert resp.status_code == 302
        target.refresh_from_db()
        assert target.status == "active"
        assert target.is_active is True

    def test_last_superadmin_cannot_be_demoted(self, client, staff_users):
        client.force_login(staff_users["superadmin"])
        resp = client.post(
            "/adminpanel/users/",
            {
                "action": "change_role",
                "user_id": str(staff_users["superadmin"].id),
                "role": "dueno",
            },
        )
        assert resp.status_code == 302
        staff_users["superadmin"].refresh_from_db()
        assert staff_users["superadmin"].role == "superadmin"

    def test_dueno_cannot_promote_above_self(self, client, staff_users):
        client.force_login(staff_users["dueno"])
        target = staff_users["cliente"]
        resp = client.post(
            "/adminpanel/users/",
            {"action": "change_role", "user_id": str(target.id), "role": "superadmin"},
        )
        assert resp.status_code == 403
        target.refresh_from_db()
        assert target.role == "cliente"

    def test_refund_error_is_a_flash_not_a_500(self, client, staff_users, payment):
        # Double-clicking the refund button must not crash the panel.
        payment.status = Payment.Status.REFUNDED
        payment.save(update_fields=["status"])
        client.force_login(staff_users["dueno"])
        resp = client.post(
            "/adminpanel/payments/",
            {"action": "refund", "payment_id": str(payment.id)},
        )
        assert resp.status_code == 302
        msgs = [str(m) for m in resp.wsgi_request._messages]
        assert any("ya fue reembolsado" in m for m in msgs)

    def test_reject_transfer_error_is_a_flash_not_a_500(self, client, staff_users, payment):
        payment.status = Payment.Status.CAPTURED
        payment.save(update_fields=["status"])
        client.force_login(staff_users["recepcionista"])
        resp = client.post(
            "/adminpanel/payments/",
            {
                "action": "reject_transfer",
                "payment_id": str(payment.id),
                "rejection_reason": "tarde",
            },
        )
        assert resp.status_code == 302
        msgs = [str(m) for m in resp.wsgi_request._messages]
        assert any("ya fue procesado" in m for m in msgs)

    def test_gerente_sees_no_revenue_on_reports(self, client, staff_users):
        client.force_login(staff_users["gerente"])
        resp = client.get("/adminpanel/reports/")
        assert resp.status_code == 200
        assert b"Restringido" in resp.content
        assert resp.context["can_see_revenue"] is False

    def test_dueno_sees_revenue_on_reports(self, client, staff_users):
        client.force_login(staff_users["dueno"])
        resp = client.get("/adminpanel/reports/")
        assert resp.status_code == 200
        assert resp.context["can_see_revenue"] is True
        assert b"Restringido" not in resp.content

    def test_recepcionista_cannot_change_role(self, client, staff_users):
        client.force_login(staff_users["recepcionista"])
        target = staff_users["cliente"]
        resp = client.post(
            "/adminpanel/users/",
            {"action": "change_role", "user_id": str(target.id), "role": "superadmin"},
        )
        assert resp.status_code == 403
        target.refresh_from_db()
        assert target.role == "cliente"

    def test_recepcionista_cannot_edit_bank_settings(self, client, staff_users, venue):
        client.force_login(staff_users["recepcionista"])
        resp = client.post(
            "/adminpanel/settings/",
            {"action": "update_club", "bank_name": "Banco Hackeado"},
        )
        assert resp.status_code == 403
        venue.refresh_from_db()
        assert venue.bank_name != "Banco Hackeado"

    def test_recepcionista_cannot_view_settings(self, client, staff_users, venue):
        client.force_login(staff_users["recepcionista"])
        resp = client.get("/adminpanel/settings/")
        assert resp.status_code == 403

    def test_recepcionista_cannot_view_audit(self, client, staff_users):
        client.force_login(staff_users["recepcionista"])
        resp = client.get("/adminpanel/audit/")
        assert resp.status_code == 403

    def test_recepcionista_cannot_view_reports(self, client, staff_users):
        client.force_login(staff_users["recepcionista"])
        resp = client.get("/adminpanel/reports/")
        assert resp.status_code == 403

    def test_recepcionista_cannot_export_csv(self, client, staff_users, booking):
        client.force_login(staff_users["recepcionista"])
        resp = client.get("/adminpanel/reports/?export=csv")
        assert resp.status_code == 403

    def test_gerente_cannot_refund(self, client, staff_users, payment):
        client.force_login(staff_users["gerente"])
        resp = client.post(
            "/adminpanel/payments/",
            {"action": "refund", "payment_id": str(payment.id)},
        )
        assert resp.status_code == 403
        payment.refresh_from_db()
        assert payment.status != Payment.Status.REFUNDED

    def test_gerente_cannot_change_role(self, client, staff_users):
        client.force_login(staff_users["gerente"])
        target = staff_users["cliente"]
        resp = client.post(
            "/adminpanel/users/",
            {"action": "change_role", "user_id": str(target.id), "role": "gerente"},
        )
        assert resp.status_code == 403

    def test_gerente_cannot_edit_bank_settings(self, client, staff_users, venue):
        client.force_login(staff_users["gerente"])
        resp = client.post(
            "/adminpanel/settings/",
            {"action": "update_club", "bank_name": "Banco Hackeado"},
        )
        assert resp.status_code == 403

    def test_gerente_cannot_export_csv(self, client, staff_users, booking):
        client.force_login(staff_users["gerente"])
        resp = client.get("/adminpanel/reports/?export=csv")
        assert resp.status_code == 403

    def test_gerente_can_view_reports(self, client, staff_users, booking):
        client.force_login(staff_users["gerente"])
        resp = client.get("/adminpanel/reports/")
        assert resp.status_code == 200

    def test_gerente_can_confirm_transfer(self, client, staff_users, payment, monkeypatch):
        from apps.notifications.services import NotificationService

        monkeypatch.setattr(NotificationService, "notify", staticmethod(lambda *a, **k: None))
        client.force_login(staff_users["gerente"])
        resp = client.post(
            "/adminpanel/payments/",
            {"action": "confirm_transfer", "payment_id": str(payment.id)},
        )
        assert resp.status_code == 302

    def test_dueno_can_refund(self, client, staff_users, payment, monkeypatch):
        from apps.notifications.services import NotificationService

        monkeypatch.setattr(NotificationService, "notify", staticmethod(lambda *a, **k: None))
        client.force_login(staff_users["dueno"])
        resp = client.post(
            "/adminpanel/payments/",
            {"action": "refund", "payment_id": str(payment.id)},
        )
        assert resp.status_code == 302
        payment.refresh_from_db()
        assert payment.status == Payment.Status.REFUNDED

    def test_dueno_can_export_csv(self, client, staff_users, booking):
        client.force_login(staff_users["dueno"])
        resp = client.get("/adminpanel/reports/?export=csv")
        assert resp.status_code == 200
        assert resp["Content-Type"] == "text/csv"

    def test_dueno_can_change_role_to_gerente(self, client, staff_users):
        client.force_login(staff_users["dueno"])
        target = staff_users["cliente"]
        resp = client.post(
            "/adminpanel/users/",
            {"action": "change_role", "user_id": str(target.id), "role": "gerente"},
        )
        assert resp.status_code == 302
        target.refresh_from_db()
        assert target.role == "gerente"

    def test_dueno_cannot_promote_to_superadmin(self, client, staff_users):
        # Privilege escalation is refused with 403, not a soft flash + redirect.
        client.force_login(staff_users["dueno"])
        target = staff_users["recepcionista"]
        resp = client.post(
            "/adminpanel/users/",
            {"action": "change_role", "user_id": str(target.id), "role": "superadmin"},
        )
        assert resp.status_code == 403
        target.refresh_from_db()
        assert target.role == "recepcionista"

    def test_superadmin_can_grant_superadmin(self, client, staff_users):
        client.force_login(staff_users["superadmin"])
        target = staff_users["recepcionista"]
        resp = client.post(
            "/adminpanel/users/",
            {"action": "change_role", "user_id": str(target.id), "role": "superadmin"},
        )
        assert resp.status_code == 302
        target.refresh_from_db()
        assert target.role == "superadmin"

    def test_dueno_can_edit_bank_settings(self, client, staff_users, venue):
        client.force_login(staff_users["dueno"])
        resp = client.post(
            "/adminpanel/settings/",
            {"action": "update_club", "bank_name": "Banco Pichincha"},
        )
        assert resp.status_code == 302
        venue.refresh_from_db()
        assert venue.bank_name == "Banco Pichincha"

    def test_court_image_upload_rejects_bad_type(self, client, staff_users, venue):
        client.force_login(staff_users["recepcionista"])
        bad = SimpleUploadedFile("evil.php", b"<?php ?>", content_type="application/x-php")
        resp = client.post(
            "/adminpanel/courts/",
            {"action": "create_court", "name": "Cancha X", "image": bad},
        )
        assert resp.status_code == 302
        assert not Court.objects.filter(name="Cancha X").exists()

    def test_edit_event_invalid_capacity_rejected(self, client, staff_users):
        from apps.events.models import Event

        client.force_login(staff_users["recepcionista"])
        event = Event.objects.create(
            title="Prueba",
            title_es="Prueba",
            start_at=timezone.now(),
            end_at=timezone.now() + timedelta(hours=2),
            status="published",
            capacity=10,
            created_by=staff_users["dueno"],
        )
        resp = client.post(
            "/adminpanel/events/",
            {
                "action": "edit_event",
                "event_id": str(event.id),
                "capacity": "not-a-number",
            },
        )
        assert resp.status_code == 302
        event.refresh_from_db()
        assert event.capacity == 10

    def test_edit_banner_invalid_sort_order_rejected(self, client, staff_user, banner):
        client.force_login(staff_user)
        resp = client.post(
            "/adminpanel/banners/",
            {
                "action": "edit_banner",
                "banner_id": str(banner.id),
                "sort_order": "not-a-number",
            },
        )
        assert resp.status_code == 302
        banner.refresh_from_db()
        assert banner.sort_order == 1


class TestAdminCalendarCancelFreesSlots:
    """Cancelling from the panel must free the court, not just flip a status.

    `_action_cancel_booking` called `booking.transition_to("cancelled")`
    directly: the status changed and nothing else happened. The TimeSlot rows
    stayed BOOKED so the hour stayed unbookable for every other customer, the
    BookingSlot rows were left behind, and the player was never told their
    reservation was cancelled. The very same file already carried a comment
    about this exact mistake in `_action_mark_noshow`; the cancel path beside
    it was never fixed. It had not been exercised in production yet, so the
    audit log holds zero `admin.booking_cancel` events.
    """

    def test_panel_cancel_frees_slots_and_notifies(self, client, staff_users, court):
        from django.contrib.auth import get_user_model as gum

        from apps.bookings.services import BookingService
        from apps.courts.models import CourtSchedule
        from apps.notifications.models import Notification
        from apps.scheduling.models import TimeSlot

        User = gum()
        customer = User.objects.create_user(
            email="cust-cancel@test.com", password="pass12345", role="cliente"
        )
        day = (timezone.now() + timedelta(days=2)).date()
        CourtSchedule.objects.get_or_create(
            court=court,
            weekday=day.weekday(),
            defaults={"open_time": "08:00", "close_time": "22:00", "is_active": True},
        )

        booking = BookingService.hold(customer, court, day, "10:00", 60)
        BookingService.confirm(booking)
        assert TimeSlot.objects.filter(
            court=court, date=day, status=TimeSlot.Status.BOOKED
        ).exists()

        client.force_login(staff_users["recepcionista"])
        resp = client.post(
            "/adminpanel/calendar/",
            {"action": "cancel_booking", "booking_id": booking.id, "date": str(day)},
        )
        assert resp.status_code == 302

        booking.refresh_from_db()
        assert booking.status == "cancelled"

        still_booked = TimeSlot.objects.filter(
            court=court, date=day, status=TimeSlot.Status.BOOKED
        )
        assert not still_booked.exists(), (
            "panel cancel left the court marked booked, so the hour can never be "
            "rebooked by another customer"
        )
        assert booking.slots.count() == 0, "BookingSlot rows were left behind"
        assert Notification.objects.filter(
            user=customer, event_type="booking_cancelled"
        ).exists(), "the player was never told their reservation was cancelled"

    def test_panel_cancel_of_already_cancelled_is_refused(self, client, staff_users, court):
        """A second cancel must fail loudly rather than raise a 500."""
        from django.contrib.auth import get_user_model as gum

        from apps.bookings.services import BookingService
        from apps.courts.models import CourtSchedule

        User = gum()
        customer = User.objects.create_user(
            email="cust-twice@test.com", password="pass12345", role="cliente"
        )
        day = (timezone.now() + timedelta(days=2)).date()
        CourtSchedule.objects.get_or_create(
            court=court,
            weekday=day.weekday(),
            defaults={"open_time": "08:00", "close_time": "22:00", "is_active": True},
        )
        booking = BookingService.hold(customer, court, day, "12:00", 60)
        BookingService.confirm(booking)
        BookingService.cancel(booking)

        client.force_login(staff_users["recepcionista"])
        resp = client.post(
            "/adminpanel/calendar/",
            {"action": "cancel_booking", "booking_id": booking.id, "date": str(day)},
        )
        assert resp.status_code == 302
        booking.refresh_from_db()
        assert booking.status == "cancelled"
