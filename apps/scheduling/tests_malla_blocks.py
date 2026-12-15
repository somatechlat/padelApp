"""C2–C5: the "Bloquear / Academia" system and its safety rules.

The single most important property proven here: **a block NEVER deletes or
moves an existing booking**. A clash raises a warning first; after explicit
confirmation only free slots flip to BLOCKED and the sold reservations stay
exactly as they were sold.

Also covered: one-off blocks, recurring weekly rules (materialization, the
"until" end date, removal freeing exactly what it blocked), block labels and
the day view rendering the reason.
"""

from datetime import time, timedelta

import pytest
from django.utils import timezone

from apps.scheduling.models import SlotBlockRule, TimeSlot
from apps.scheduling.services import BlockService, SlotService

pytestmark = pytest.mark.django_db


def _day(days_ahead=2):
    day = timezone.localdate() + timedelta(days=days_ahead)
    while day.weekday() >= 5:  # keep to weekdays for determinism
        days_ahead += 1
        day = timezone.localdate() + timedelta(days=days_ahead)
    return day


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
def staff_user(django_user_model):
    return django_user_model.objects.create_user(
        email="recepcion@club.com", password="secret123", role="recepcionista", email_verified=True
    )


@pytest.fixture
def booked_slot(court, django_user_model):
    """An existing, confirmed booking at 17:00 of the target day — the sacred one."""
    from apps.bookings.models import Booking, BookingSlot

    day = _day()
    SlotService.generate_day(court, day)
    slot = TimeSlot.objects.get(court=court, date=day, start=time(17, 0))
    user = django_user_model.objects.create_user(
        email="socio@club.com", password="secret123", role="cliente", email_verified=True
    )
    booking = Booking.objects.create(
        user=user,
        court=court,
        date=day,
        start_time=time(17, 0),
        end_time=time(18, 0),
        duration_minutes=60,
        players=4,
        price="40.00",
        status=Booking.Status.CONFIRMED,
    )
    BookingSlot.objects.create(booking=booking, slot=slot)
    slot.status = TimeSlot.Status.BOOKED
    slot.save()
    return booking, slot


class TestOneOffBlock:
    def test_block_once_flips_only_free_slots(self, court):
        day = _day()
        blocked_ids, skipped = BlockService.block_once(
            court, [day], time(9, 0), time(11, 0), "Academia"
        )
        assert len(blocked_ids) == 4  # 09:00, 09:30, 10:00, 10:30
        assert skipped == 0
        slots = TimeSlot.objects.filter(court=court, date=day, start__gte=time(9, 0), start__lt=time(11, 0))
        assert all(s.status == TimeSlot.Status.BLOCKED for s in slots)
        assert all(s.block_reason == "Academia" for s in slots)
        assert all(s.block_rule is None for s in slots)  # one-off: no rule row

    def test_block_once_leaves_bookings_untouched(self, court, booked_slot):
        booking, slot = booked_slot
        blocked_ids, skipped = BlockService.block_once(
            court, [booking.date], time(17, 0), time(19, 0), "Academia"
        )
        slot.refresh_from_db()
        booking.refresh_from_db()
        assert slot.id not in blocked_ids
        assert slot.status == TimeSlot.Status.BOOKED  # still booked
        assert booking.status == booking.Status.CONFIRMED
        assert booking.start_time == time(17, 0)
        # 17:00 sold; 17:30 18:00 18:30 blocked
        assert len(blocked_ids) == 3

    def test_block_label_defaults_and_reasons(self, court):
        day = _day()
        BlockService.block_once(court, [day], time(9, 0), time(10, 0), "Torneo interno")
        slot = TimeSlot.objects.get(court=court, date=day, start=time(9, 0))
        assert slot.block_label == "Torneo interno"
        free = TimeSlot.objects.get(court=court, date=day, start=time(11, 0))
        assert free.block_label == "Disponible"

    def test_unblock_returns_the_slot_to_available(self, court):
        day = _day()
        BlockService.block_once(court, [day], time(9, 0), time(10, 0), "Academia")
        slot = TimeSlot.objects.get(court=court, date=day, start=time(9, 0))
        slot.status = TimeSlot.Status.AVAILABLE
        slot.block_reason = ""
        slot.save()
        slot.refresh_from_db()
        assert slot.status == TimeSlot.Status.AVAILABLE
        assert slot.block_label == "Disponible"


class TestConflictWarning:
    def test_conflicts_reports_the_sold_bookings(self, court, booked_slot):
        booking, _slot = booked_slot
        conflicts = BlockService.conflicts(
            court, [booking.date], time(16, 0), time(19, 0)
        )
        assert [b.id for b in conflicts] == [booking.id]

    def test_conflicts_ignores_cancelled_bookings(self, court, booked_slot):
        booking, _slot = booked_slot
        booking.status = booking.Status.CANCELLED
        booking.save()
        assert BlockService.conflicts(court, [booking.date], time(16, 0), time(19, 0)) == []

    def test_conflicts_only_when_times_overlap(self, court, booked_slot):
        booking, _slot = booked_slot
        assert BlockService.conflicts(court, [booking.date], time(18, 0), time(20, 0)) == []
        assert BlockService.conflicts(court, [booking.date], time(15, 0), time(17, 0)) == []


class TestRecurringRule:
    def _rule(self, court, weekdays=(0,), end_date=None):
        return SlotBlockRule.objects.create(
            court=court,
            reason="Academia",
            weekdays=list(weekdays),
            start_time=time(17, 0),
            end_time=time(19, 0),
            start_date=timezone.localdate(),
            end_date=end_date,
        )

    def test_rule_blocks_its_weekdays(self, court):
        day = _day()  # a weekday
        rule = self._rule(court, weekdays=(day.weekday(),))
        BlockService.materialize(rule, days=14)
        hits = TimeSlot.objects.filter(
            court=court, date=day, start__gte=time(17, 0), start__lt=time(19, 0)
        )
        assert hits.count() == 4
        assert all(s.status == TimeSlot.Status.BLOCKED for s in hits)
        assert all(s.block_rule == rule for s in hits)
        assert all(s.block_reason == "Academia" for s in hits)

    def test_rule_respects_end_date(self, court):
        day = _day()
        rule = self._rule(court, weekdays=(day.weekday(),), end_date=day)
        BlockService.materialize(rule, days=60)
        later = day + timedelta(days=7)  # same weekday, after end_date
        assert later.weekday() == day.weekday()
        assert not TimeSlot.objects.filter(
            court=court, date=later, start=time(17, 0), status=TimeSlot.Status.BLOCKED
        ).exists()

    def test_rule_covers_and_weekdays_display(self, court):
        day = _day()
        rule = self._rule(court, weekdays=(day.weekday(),))
        assert rule.covers(day) is True
        assert rule.covers(day + timedelta(days=1)) is False
        assert rule.weekdays_display

    def test_apply_day_converges_idempotently(self, court):
        day = _day()
        self._rule(court, weekdays=(day.weekday(),))
        # generate_day materializes the slots AND applies the rules (its hook),
        # so the day is already reconciled when apply_day runs explicitly.
        SlotService.generate_day(court, day)
        assert BlockService.apply_day(court, day) == 0  # converged
        assert BlockService.apply_day(court, day) == 0  # still converged
        slots = TimeSlot.objects.filter(
            court=court, date=day, start__gte=time(17, 0), start__lt=time(19, 0)
        )
        assert slots.count() == 4
        assert all(s.status == TimeSlot.Status.BLOCKED for s in slots)

    def test_apply_day_frees_slots_of_deactivated_rules(self, court):
        day = _day()
        rule = self._rule(court, weekdays=(day.weekday(),))
        SlotService.generate_day(court, day)
        BlockService.apply_day(court, day)
        rule.active = False
        rule.save()
        BlockService.apply_day(court, day)
        slots = TimeSlot.objects.filter(
            court=court, date=day, start__gte=time(17, 0), start__lt=time(19, 0)
        )
        assert slots.count() == 4  # not vacuous: the slots exist
        assert all(s.status == TimeSlot.Status.AVAILABLE for s in slots)
        assert all(s.block_rule is None for s in slots)

    def test_apply_day_never_touches_booked_slots(self, court, booked_slot):
        booking, slot = booked_slot
        self._rule(court, weekdays=(booking.date.weekday(),))
        BlockService.apply_day(court, booking.date)
        slot.refresh_from_db()
        booking.refresh_from_db()
        assert slot.status == TimeSlot.Status.BOOKED
        assert booking.status == booking.Status.CONFIRMED

    def test_release_rule_frees_exactly_its_slots(self, court):
        day = _day()
        rule = self._rule(court, weekdays=(day.weekday(),))
        other_rule = SlotBlockRule.objects.create(
            court=court,
            reason="Torneo",
            weekdays=[day.weekday()],
            start_time=time(9, 0),
            end_time=time(10, 0),
        )
        SlotService.generate_day(court, day)
        BlockService.apply_day(court, day)
        freed = BlockService.release_rule(rule)
        assert freed == 4
        assert TimeSlot.objects.filter(
            court=court, date=day, start=time(17, 0), status=TimeSlot.Status.AVAILABLE
        ).exists()
        # the OTHER rule's block survives
        assert TimeSlot.objects.get(court=court, date=day, start=time(9, 0)).status == (
            TimeSlot.Status.BLOCKED
        )
        assert TimeSlot.objects.get(court=court, date=day, start=time(9, 0)).block_rule == other_rule

    def test_deleting_rule_frees_through_service_first(self, court):
        """The documented teardown order: release_rule, then delete."""
        day = _day()
        rule = self._rule(court, weekdays=(day.weekday(),))
        SlotService.generate_day(court, day)
        BlockService.apply_day(court, day)
        BlockService.release_rule(rule)
        rule.delete()
        assert TimeSlot.objects.filter(court=court, date=day, block_rule__isnull=False).count() == 0


class TestDayGridRendering:
    """The admin day view shows the block reason and the repeat marker."""

    def test_calendar_day_view_shows_block_reason(self, staff_user, court):
        from django.test import Client

        day = _day()
        BlockService.block_once(court, [day], time(9, 0), time(11, 0), "Academia")
        admin = Client()
        admin.force_login(staff_user)
        resp = admin.get(f"/adminpanel/calendar/?date={day.isoformat()}")
        assert resp.status_code == 200
        content = resp.content.decode()
        assert "ACADEMIA" in content.upper()
        assert "BLOQUEO" in content.upper() or "BLOQUEAR" in content.upper()

    def test_calendar_week_month_year_views_render(self, staff_user, court):
        from django.test import Client

        admin = Client()
        admin.force_login(staff_user)
        day = _day()
        for view in ("week", "month", "year"):
            resp = admin.get(f"/adminpanel/calendar/?view={view}&date={day.isoformat()}")
            assert resp.status_code == 200, f"view={view} failed"

    def test_recurring_rule_lists_with_removable_action(self, staff_user, court):
        from django.test import Client

        day = _day()
        rule = SlotBlockRule.objects.create(
            court=court,
            reason="Academia",
            weekdays=[day.weekday()],
            start_time=time(17, 0),
            end_time=time(19, 0),
            start_date=timezone.localdate(),
        )
        admin = Client()
        admin.force_login(staff_user)
        resp = admin.get(f"/adminpanel/calendar/?date={day.isoformat()}")
        assert resp.status_code == 200
        content = resp.content.decode()
        assert "Academia" in content
        assert "delete_block_rule" in content
        assert str(rule.id) in content
