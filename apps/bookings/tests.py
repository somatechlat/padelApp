import threading
from datetime import timedelta
from decimal import Decimal

import pytest
from django.utils import timezone

pytestmark = pytest.mark.django_db


def _future_day():
    return timezone.localdate() + timedelta(days=1)


class TestBookingCreation:
    def test_hold_creates_draft_booking_and_marks_slot(self, scheduled_court, user):
        from apps.bookings.services import BookingService

        booking = BookingService.hold(user, scheduled_court, _future_day(), "10:00", 60)
        assert booking.status == "pending_payment"
        assert booking.duration_minutes == 60
        assert booking.players == 1  # one person books; the wizard adds players
        assert booking.court == scheduled_court
        assert booking.price > 0
        assert booking.slots.count() == 2

    def test_price_is_per_person_and_scales_with_players(self, scheduled_court, user):
        from apps.bookings.services import BookingService

        day = _future_day()
        assert BookingService.preview(scheduled_court, day, "10:00", 60, 1) == Decimal("12.00")
        assert BookingService.preview(scheduled_court, day, "10:00", 60, 4) == Decimal("48.00")
        booking = BookingService.hold(user, scheduled_court, day, "10:00", 90, 4)
        assert booking.players == 4
        assert booking.price == Decimal("72.00")  # 12 x 4 x 1.5h

    def test_price_preview_matches_tariff(self, scheduled_court, user):
        from apps.bookings.services import BookingService

        price = BookingService.preview(scheduled_court, _future_day(), "10:00", 60)
        assert price == Decimal("12.00")

    def test_hold_rejects_already_held_slot(self, scheduled_court, user):
        from django.contrib.auth import get_user_model

        from apps.bookings.services import BookingService

        BookingService.hold(user, scheduled_court, _future_day(), "10:00", 60)
        other = get_user_model().objects.create_user(email="o@test.com", password="pass12345")
        with pytest.raises(Exception, match="disponible"):
            BookingService.hold(other, scheduled_court, _future_day(), "10:00", 60)

    def test_hold_rejects_past_time(self, scheduled_court, user):
        from apps.bookings.services import BookingService

        with pytest.raises(Exception, match="La hora ya pas"):
            BookingService.hold(
                user, scheduled_court, timezone.localdate() - timedelta(days=1), "08:00", 60
            )

    def test_confirm_booking(self, scheduled_court, user):
        from apps.bookings.services import BookingService

        booking = BookingService.hold(user, scheduled_court, _future_day(), "10:00", 60)
        BookingService.confirm(booking)
        booking.refresh_from_db()
        assert booking.status == "confirmed"
        assert all(s.slot.status == "booked" for s in booking.slots.all())

    def test_cancel_releases_slots(self, scheduled_court, user):
        from apps.bookings.services import BookingService
        from apps.scheduling.models import TimeSlot

        booking = BookingService.hold(user, scheduled_court, _future_day(), "10:00", 60)
        slot_ids = list(booking.slots.values_list("slot_id", flat=True))
        BookingService.cancel(booking)
        booking.refresh_from_db()
        assert booking.status == "cancelled"
        assert booking.slots.count() == 0
        assert all(s.status == "available" for s in TimeSlot.objects.filter(id__in=slot_ids))

    def test_cancelled_slot_can_be_rebooked(self, scheduled_court, user):
        from django.contrib.auth import get_user_model

        from apps.bookings.services import BookingService

        first = BookingService.hold(user, scheduled_court, _future_day(), "10:00", 60)
        BookingService.cancel(first)
        other = get_user_model().objects.create_user(email="re@test.com", password="pass12345")
        second = BookingService.hold(other, scheduled_court, _future_day(), "10:00", 60)
        assert second.status == "pending_payment"
        BookingService.cancel(second)

    def test_expired_hold_is_released(self, scheduled_court, user):
        from django.utils import timezone as tz

        from apps.bookings.services import BookingService
        from apps.scheduling.models import BookingHold

        booking = BookingService.hold(user, scheduled_court, _future_day(), "10:00", 60)
        BookingHold.objects.filter(user=user).update(expires_at=tz.now() - tz.timedelta(minutes=1))
        from apps.scheduling.tasks import release_expired_holds

        released = release_expired_holds()
        assert released == 1
        booking.refresh_from_db()
        assert booking.status == "cancelled"
        from apps.scheduling.models import TimeSlot

        assert TimeSlot.objects.filter(status=TimeSlot.Status.BOOKED).count() == 0
        assert TimeSlot.objects.filter(status=TimeSlot.Status.AVAILABLE).count() > 0


class TestStateMachine:
    def test_illegal_transition_rejected(self, scheduled_court, user):
        from apps.bookings.services import BookingService

        booking = BookingService.hold(user, scheduled_court, _future_day(), "10:00", 60)
        with pytest.raises(ValueError):
            booking.transition_to("completed")

    def test_transition_history_audited(self, scheduled_court, user):
        from apps.bookings.services import BookingService

        booking = BookingService.hold(user, scheduled_court, _future_day(), "10:00", 60)
        BookingService.confirm(booking)
        events = booking.events.all()
        assert events.count() == 1
        assert events[0].to_status == "confirmed"


class TestConcurrency:
    @pytest.mark.django_db(transaction=True)
    def test_no_double_booking_under_race(self, scheduled_court, user):
        from django.contrib.auth import get_user_model

        from apps.bookings.services import BookingService

        results = []

        def worker(worker_id):
            import django

            django.db.connections.close_all()
            try:
                u = get_user_model().objects.create_user(
                    email=f"race{worker_id}@test.com", password="pass12345"
                )
                b = BookingService.hold(u, scheduled_court, _future_day(), "14:00", 60)
                results.append(b)
            except Exception as e:  # noqa: BLE001
                results.append(e)
            finally:
                # Otherwise each thread's session stays open and blocks the
                # test-database teardown (DROP DATABASE ... other users),
                # which used to SIGKILL the whole pytest run.
                django.db.connections.close_all()

        # Bounded on purpose: hold() serializes these on a row lock
        # (select_for_update), so a huge thread pool just burns the pytest
        # timeout and gets SIGKILLed. Fail loud on a stall instead of hanging.
        threads = [threading.Thread(target=worker, args=(i,)) for i in range(10)]
        for t in threads:
            t.start()
        for t in threads:
            t.join(timeout=30)
        stuck = [t for t in threads if t.is_alive()]
        assert not stuck, f"{len(stuck)} worker(s) still blocked on the slot lock"

        successes = [r for r in results if not isinstance(r, Exception)]
        assert len(successes) == 1


class TestNotificationWiring:
    def test_confirm_fires_booking_confirmed(self, scheduled_court, user):
        from apps.bookings.services import BookingService
        from apps.notifications.models import Notification

        booking = BookingService.hold(user, scheduled_court, _future_day(), "10:00", 60)
        BookingService.confirm(booking)
        n = Notification.objects.get(user=user, event_type="booking_confirmed")
        assert n.data["booking_id"] == booking.id
        assert n.title == "Reserva confirmada"
        assert scheduled_court.name in n.body

    def test_cancel_fires_booking_cancelled(self, scheduled_court, user):
        from apps.bookings.services import BookingService
        from apps.notifications.models import Notification

        booking = BookingService.hold(user, scheduled_court, _future_day(), "10:00", 60)
        BookingService.cancel(booking)
        n = Notification.objects.get(user=user, event_type="booking_cancelled")
        assert n.data["booking_id"] == booking.id
