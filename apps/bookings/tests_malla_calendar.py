"""The admin calendar flows of the malla: manual booking + blocks + E3/H2.

Everything goes through the real ``CalendarView`` POST actions and the real
``BookingService`` — no shortcuts, because the acceptance criteria are about
what the receptionist's screen does:

* C6/C6c/C8: the "CLIENTE NO REGISTRADO" modal creates (or links) the guest
  account and validates name/phone/email;
* C7: the WhatsApp / Llamada checkboxes land on the booking's channel flags;
* F8: the manual booking marks the policy as accepted at the counter;
* C2–C5: "Bloquear / Academia" warns about sold reservations and NEVER
  deletes or moves them;
* E3: money actually captured reads PAGADO on the grid;
* H2: description and court type are gone from the courts list (still editable).
"""

from datetime import time, timedelta

import pytest
from django.test import Client
from django.utils import timezone

from apps.bookings.models import Booking
from apps.scheduling.models import SlotBlockRule, TimeSlot

pytestmark = pytest.mark.django_db

CAL = "/adminpanel/calendar/"


def _day(days_ahead=2):
    day = timezone.localdate() + timedelta(days=days_ahead)
    while day.weekday() >= 5:
        days_ahead += 1
        day = timezone.localdate() + timedelta(days=days_ahead)
    return day


@pytest.fixture
def staff_user(django_user_model):
    return django_user_model.objects.create_user(
        email="recepcion@club.com", password="secret123", role="recepcionista", email_verified=True
    )


@pytest.fixture
def admin(staff_user):
    c = Client()
    c.force_login(staff_user)
    return c


@pytest.fixture
def court(venue):
    """A real bookable court: priced AND scheduled (08:00-22:00 every day)."""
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
def client_user(django_user_model):
    return django_user_model.objects.create_user(
        email="socio@club.com", password="secret123", role="cliente", email_verified=True
    )


def _booking_payload(court, day, **extra):
    data = {
        "action": "create_booking",
        "date": day.isoformat(),
        "view": "day",
        "court_id": court.id,
        "start_time": "17:00",
        "duration": "60",
        "players": "4",
    }
    data.update(extra)
    return data


class TestManualBookingRegistered:
    def test_creates_confirmed_booking_marking_policy_accepted(
        self, admin, court, client_user
    ):
        day = _day()
        resp = admin.post(CAL, _booking_payload(court, day, user_id=client_user.id))
        assert resp.status_code == 302
        booking = Booking.objects.get()
        assert booking.user == client_user
        assert booking.status == Booking.Status.CONFIRMED
        assert booking.policy_accepted is True  # F8: accepted at the counter
        assert booking.policy_accepted_at is not None
        assert booking.channel == "mostrador"  # walk-in, no checkbox
        # the slots are really BOOKED — hold/confirm, not a bare create
        assert not TimeSlot.objects.filter(
            court=court, date=day, start=time(17, 0), status=TimeSlot.Status.AVAILABLE
        ).exists()

    def test_channel_checkboxes_stay_on_the_row(self, admin, court, client_user):
        day = _day()
        resp = admin.post(
            CAL,
            _booking_payload(
                court,
                day,
                user_id=client_user.id,
                channel_whatsapp="1",
                channel_llamada="1",
            ),
        )
        assert resp.status_code == 302
        assert Booking.objects.get().channel_flags == ("whatsapp", "llamada")

    def test_only_whatsapp_checkbox(self, admin, court, client_user):
        day = _day()
        admin.post(CAL, _booking_payload(court, day, user_id=client_user.id, channel_whatsapp="1"))
        assert Booking.objects.get().channel_flags == ("whatsapp",)

    def test_missing_client_is_an_error_not_a_crash(self, admin, court):
        day = _day()
        resp = admin.post(CAL, _booking_payload(court, day))
        assert resp.status_code == 302
        assert not Booking.objects.exists()

    def test_invalid_duration_is_rejected(self, admin, court, client_user):
        day = _day()
        admin.post(CAL, _booking_payload(court, day, user_id=client_user.id, duration="45"))
        assert not Booking.objects.exists()

    def test_players_out_of_range_is_rejected(self, admin, court, client_user):
        day = _day()
        admin.post(CAL, _booking_payload(court, day, user_id=client_user.id, players="9"))
        assert not Booking.objects.exists()


class TestManualBookingGuest:
    """C6/C8: unregistered player — the modal's own fields."""

    def _guest_payload(self, court, day, **extra):
        data = _booking_payload(court, day, guest_mode="1", **extra)
        data.pop("user_id", None)
        data.update(
            {
                "guest_full_name": "Maria Zambrano",
                "guest_phone": "0991234567",
                "guest_email": "maria@example.com",
            }
        )
        data.update(extra)
        return data

    def test_guest_booking_creates_lightweight_account(
        self, admin, court, django_user_model
    ):
        day = _day()
        resp = admin.post(CAL, self._guest_payload(court, day))
        assert resp.status_code == 302
        booking = Booking.objects.get()
        assert booking.guest_name == "Maria Zambrano"
        assert booking.guest_phone == "0991234567"
        assert booking.guest_email == "maria@example.com"
        guest = django_user_model.objects.get(email="maria@example.com")
        assert booking.user == guest
        assert guest.role == "cliente"
        assert guest.email_verified is False  # cannot log in until verified
        assert not guest.has_usable_password()
        assert booking.policy_accepted is True

    def test_existing_email_is_linked_and_the_modal_says_so(
        self, admin, court, django_user_model
    ):
        existing = django_user_model.objects.create_user(
            email="maria@example.com", password="s3cretPW", role="cliente", email_verified=True
        )
        day = _day()
        resp = admin.post(CAL, self._guest_payload(court, day))
        assert resp.status_code == 302
        assert Booking.objects.get().user == existing
        assert not django_user_model.objects.filter(email="maria@example.com").exclude(
            pk=existing.pk
        ).exists()
        # the notice reached the operator (via the messages framework)
        messages = [str(m) for m in resp.wsgi_request._messages]
        assert any("vinculada" in m for m in messages)

    def test_short_name_is_rejected(self, admin, court):
        day = _day()
        admin.post(CAL, self._guest_payload(court, day, guest_full_name="A"))
        assert not Booking.objects.exists()

    def test_missing_phone_is_rejected(self, admin, court):
        day = _day()
        admin.post(CAL, self._guest_payload(court, day, guest_phone=""))
        assert not Booking.objects.exists()

    def test_bad_email_is_rejected(self, admin, court):
        day = _day()
        admin.post(CAL, self._guest_payload(court, day, guest_email="no-es-correo"))
        assert not Booking.objects.exists()


class TestEmailLookupNotice:
    """C6c: the modal asks the server before submitting."""

    def test_lookup_reports_existing_account(self, admin, django_user_model):
        django_user_model.objects.create_user(
            email="maria@example.com", password="s3cretPW", role="cliente", email_verified=True
        )
        resp = admin.get(CAL + "?action=lookup_email&email=maria@example.com")
        assert resp.status_code == 200
        assert resp.json()["exists"] is True

    def test_lookup_reports_unknown_email(self, admin):
        resp = admin.get(CAL + "?action=lookup_email&email=nadie@example.com")
        assert resp.json()["exists"] is False


class TestFreeStarts:
    """C8: the start-time combo offers only truly free times."""

    def test_excludes_the_slots_of_an_existing_booking(self, admin, court, client_user):
        day = _day()
        admin.post(CAL, _booking_payload(court, day, user_id=client_user.id))
        resp = admin.get(
            CAL + f"?action=free_starts&court_id={court.id}&date={day.isoformat()}&duration_minutes=60"
        )
        starts = resp.json()["starts"]
        assert "17:00" not in starts  # taken
        assert "17:30" not in starts  # the 60-min booking covers it
        assert "18:30" in starts  # first free after the booking

    def test_longer_duration_needs_consecutive_slots(self, admin, court, client_user):
        day = _day()
        admin.post(CAL, _booking_payload(court, day, user_id=client_user.id))
        resp = admin.get(
            CAL + f"?action=free_starts&court_id={court.id}&date={day.isoformat()}&duration_minutes=120"
        )
        starts = resp.json()["starts"]
        assert "16:30" not in starts  # would need 17:00/17:30, inside the booking
        assert "17:00" not in starts
        assert "18:00" in starts  # 4 consecutive free slots from here


class TestBlockActions:
    """C2–C4: creating blocks through the real POST action."""

    def _block_payload(self, court, day, **extra):
        data = {
            "action": "create_block",
            "date": day.isoformat(),
            "view": "day",
            "court_id": court.id,
            "reason": "Academia",
            "start_time": "17:00",
            "end_time": "19:00",
            "repeat": "once",
            "weekdays": [str(day.weekday())],
        }
        data.update(extra)
        return data

    def test_conflicting_block_warns_and_changes_nothing(self, admin, court, client_user):
        """The sacred rule: the warning comes first and no row is touched."""
        day = _day()
        admin.post(CAL, _booking_payload(court, day, user_id=client_user.id))
        booking = Booking.objects.get()
        resp = admin.post(CAL, self._block_payload(court, day))
        assert resp.status_code == 302
        messages = [str(m) for m in resp.wsgi_request._messages]
        assert any("AVISO" in m for m in messages)
        booking.refresh_from_db()
        assert booking.status == Booking.Status.CONFIRMED  # untouched
        slot = TimeSlot.objects.get(court=court, date=day, start=time(17, 0))
        assert slot.status == TimeSlot.Status.BOOKED  # still booked
        # and the rest of the range was NOT blocked either (no silent partial)
        assert not TimeSlot.objects.filter(
            court=court, date=day, start=time(18, 0), status=TimeSlot.Status.BLOCKED
        ).exists()

    def test_forced_block_blocks_free_slots_and_keeps_the_booking(
        self, admin, court, client_user
    ):
        day = _day()
        admin.post(CAL, _booking_payload(court, day, user_id=client_user.id))
        booking = Booking.objects.get()
        resp = admin.post(CAL, self._block_payload(court, day, force="1"))
        assert resp.status_code == 302
        booking.refresh_from_db()
        assert booking.status == Booking.Status.CONFIRMED
        slot = TimeSlot.objects.get(court=court, date=day, start=time(17, 0))
        assert slot.status == TimeSlot.Status.BOOKED
        assert TimeSlot.objects.get(court=court, date=day, start=time(18, 0)).status == (
            TimeSlot.Status.BLOCKED
        )

    def test_one_off_block_flips_free_slots(self, admin, court):
        day = _day()
        admin.post(CAL, self._block_payload(court, day))
        slots = TimeSlot.objects.filter(
            court=court, date=day, start__gte=time(17, 0), start__lt=time(19, 0)
        )
        assert slots.count() == 4
        assert all(s.status == TimeSlot.Status.BLOCKED for s in slots)
        assert all(s.block_reason == "Academia" for s in slots)

    def test_weekly_block_creates_a_rule(self, admin, court):
        day = _day()
        admin.post(CAL, self._block_payload(court, day, repeat="weekly"))
        rule = SlotBlockRule.objects.get()
        assert rule.reason == "Academia"
        assert day.weekday() in rule.weekdays
        assert rule.start_time == time(17, 0)
        assert rule.end_time == time(19, 0)

    def test_weekly_rule_delete_frees_its_slots(self, admin, court):
        day = _day()
        admin.post(CAL, self._block_payload(court, day, repeat="weekly"))
        rule = SlotBlockRule.objects.get()
        admin.post(CAL, {"action": "delete_block_rule", "rule_id": rule.id, "date": day.isoformat()})
        assert not SlotBlockRule.objects.exists()
        assert TimeSlot.objects.get(court=court, date=day, start=time(17, 0)).status == (
            TimeSlot.Status.AVAILABLE
        )

    def test_block_without_weekdays_is_rejected(self, admin, court):
        day = _day()
        admin.post(CAL, self._block_payload(court, day, weekdays=[]))
        assert not TimeSlot.objects.filter(court=court, date=day, status=TimeSlot.Status.BLOCKED).exists()

    def test_end_before_start_is_rejected(self, admin, court):
        day = _day()
        admin.post(CAL, self._block_payload(court, day, start_time="19:00", end_time="17:00"))
        assert not TimeSlot.objects.filter(court=court, date=day, status=TimeSlot.Status.BLOCKED).exists()


class TestPagadoBadge:
    """E3: captured money reads PAGADO on the calendar grid."""

    def _make_booking_with_payment(self, court, client_user, day, status):
        from apps.payments.models import Payment

        booking = Booking.objects.create(
            user=client_user,
            court=court,
            date=day,
            start_time=time(17, 0),
            end_time=time(18, 0),
            duration_minutes=60,
            players=4,
            price="40.00",
            status=Booking.Status.CONFIRMED,
        )
        Payment.objects.create(
            booking=booking,
            user=client_user,
            method=Payment.Method.CASH,
            amount="40.00",
            status=status,
        )
        return booking

    def test_captured_payment_shows_pagado(self, admin, court, client_user):
        from apps.payments.models import Payment

        day = _day()
        self._make_booking_with_payment(court, client_user, day, Payment.Status.CAPTURED)
        resp = admin.get(CAL + f"?date={day.isoformat()}")
        assert "PAGADO" in resp.content.decode()

    def test_pending_payment_shows_no_pagado(self, admin, court, client_user):
        from apps.payments.models import Payment

        day = _day()
        self._make_booking_with_payment(court, client_user, day, Payment.Status.PENDING)
        resp = admin.get(CAL + f"?date={day.isoformat()}")
        assert "PAGADO" not in resp.content.decode()

    def test_payment_status_label_is_pagado(self):
        """The canonical E3 label (apps/payments is another module's code)."""
        from apps.payments.models import Payment

        assert Payment.Status.CAPTURED.label == "PAGADO"


class TestCourtsScreenH2:
    """H2: description and court type leave the list, stay in the form."""

    def test_list_columns_are_gone(self, admin, court):
        court.description = "Cancha techada con iluminacion LED"
        court.save()
        resp = admin.get("/adminpanel/courts/")
        assert resp.status_code == 200
        content = resp.content.decode()
        assert "<th>Descripcion</th>" not in content
        assert "<th>Tipo</th>" not in content
        assert "get_court_type_display" not in content  # no type badge in the row

    def test_form_still_edits_description_and_type(self, admin, court):
        resp = admin.get("/adminpanel/courts/")
        content = resp.content.decode()
        assert 'name="description"' in content  # still an editable field
        assert 'name="court_type"' in content


class TestModalShowsConfigDurations:
    """C11: the modal's duration options come from config, not hardcoded."""

    def test_default_durations_offered(self, admin, court):
        resp = admin.get(CAL)
        content = resp.content.decode()
        for duration in ("60", "90", "120"):
            assert f'value="{duration}"' in content

    def test_configured_durations_offered(self, admin, court):
        from apps.common.models import SiteConfig

        cfg = SiteConfig.load()
        cfg.booking_durations = "45,60"
        cfg.save()
        resp = admin.get(CAL)
        content = resp.content.decode()
        assert 'value="45"' in content
        assert 'value="120"' not in content
