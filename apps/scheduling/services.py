from datetime import datetime, timedelta

from django.db import transaction
from django.utils import timezone

from apps.scheduling.models import MaintenanceWindow, SlotBlockRule, TimeSlot

SLOT_MINUTES = 30


class SlotService:
    @staticmethod
    def generate_day(court, day):
        """Create the 30-min slots `court` sells on `day`, reconciled to today's schedule.

        This is what makes a schedule change reach availability. It compares
        what the active ``CourtSchedule`` implies with the rows already stored
        instead of returning early when the day was generated before:

        * free rows outside the new window are deleted, so nothing outside
          opening hours can be picked up afterwards;
        * rows the new window implies are created;
        * rows that are not free (booked / held / blocked) are never touched —
          a reservation already sold survives the club changing its hours.

        Both writes are idempotent, so two concurrent requests for the same
        day converge on the same grid (``ignore_conflicts`` on the unique
        ``(court, date, start)`` constraint).
        """
        if day < timezone.localdate():
            return []
        schedules = court.schedules.filter(is_active=True, weekday=day.weekday())
        desired = []  # (start, end) pairs the schedule implies
        for schedule in schedules:
            t = schedule.open_time
            end_limit = schedule.close_time
            while True:
                end = (datetime.combine(day, t) + timedelta(minutes=SLOT_MINUTES)).time()
                if t >= end_limit or end > end_limit:
                    break
                desired.append((t, end))
                t = end

        existing = list(TimeSlot.objects.filter(court=court, date=day))
        stored = {(s.start, s.end) for s in existing}
        wanted = set(desired)
        stale_free = [
            s.id
            for s in existing
            if (s.start, s.end) not in wanted and s.status == TimeSlot.Status.AVAILABLE
        ]
        missing = [
            TimeSlot(court=court, date=day, start=start, end=end)
            for start, end in desired
            if (start, end) not in stored
        ]
        with transaction.atomic():
            if stale_free:
                TimeSlot.objects.filter(id__in=stale_free).delete()
            if missing:
                TimeSlot.objects.bulk_create(missing, ignore_conflicts=True)
        # Recurring "Academia"/block rules land after the grid is reconciled,
        # so a freshly created slot is blocked in the same request. Idempotent
        # and it never touches booked/held rows.
        BlockService.apply_day(court, day)
        return list(TimeSlot.objects.filter(court=court, date=day).order_by("start"))

    @staticmethod
    def _is_in_maintenance(slot, windows):
        slot_start = datetime.combine(slot.date, slot.start, tzinfo=timezone.get_current_timezone())
        slot_end = datetime.combine(slot.date, slot.end, tzinfo=timezone.get_current_timezone())
        for w in windows:
            if slot_start < w.end and slot_end > w.start:
                return True
        return False

    @staticmethod
    def available_slots(court, day):
        slots = TimeSlot.objects.filter(
            court=court, date=day, status=TimeSlot.Status.AVAILABLE
        ).order_by("start")
        now = timezone.localtime()
        windows = list(
            MaintenanceWindow.objects.filter(court=court).filter(
                start__date__lte=day, end__date__gte=day
            )
        )
        result = []
        tz = timezone.get_current_timezone()
        for s in slots:
            start_dt = datetime.combine(s.date, s.start, tzinfo=tz)
            if day == now.date() and start_dt <= now:
                continue
            if SlotService._is_in_maintenance(s, windows):
                continue
            result.append(s)
        return result

    @staticmethod
    def slots_in_range(court, day, start_time, duration_minutes):
        count = duration_minutes // SLOT_MINUTES
        start_dt = datetime.combine(day, start_time)
        ids = []
        for i in range(count):
            st = (start_dt + timedelta(minutes=SLOT_MINUTES * i)).time()
            slot = TimeSlot.objects.filter(court=court, date=day, start=st).first()
            if slot:
                ids.append(slot.id)
        return list(TimeSlot.objects.filter(id__in=ids).order_by("start"))


class BlockService:
    """The "Bloquear / Academia" system: recurring and one-off court blocks.

    A recurring block is a persistent ``SlotBlockRule`` (days of the week +
    time range + optional end date) that materializes as blocked ``TimeSlot``
    rows. A one-off block just flips the slots of one date range, exactly like
    the original per-slot button.

    Safety rules, enforced here and not in the views:

    * a booked or held slot is NEVER deleted, moved or unbooked — the block
      simply does not land on it and the caller is told about the clash;
    * freeing a rule only frees the slots that rule itself blocked;
    * every step is idempotent, so generating the same day twice converges.
    """

    # How far ahead a new rule pre-writes its blocked slots. Days after the
    # horizon materialize on demand from SlotService.generate_day.
    HORIZON_DAYS = 60

    @staticmethod
    def rules_for(court, day):
        """Active rules of `court` that cover `day`, ordered deterministically."""
        rules = SlotBlockRule.objects.filter(court=court, active=True).order_by("id")
        return [r for r in rules if r.covers(day)]

    @staticmethod
    def apply_day(court, day):
        """Reconcile rule-based blocks for one court-day. Idempotent.

        * slots blocked by a rule that no longer covers them (rule deleted,
          deactivated, past its end date or outside its weekdays) are freed;
        * free slots inside a covering rule's range become blocked, keeping a
          booking that already occupies the range untouched.
        """
        rules = BlockService.rules_for(court, day)
        covered_ids = [r.id for r in rules]
        stale = TimeSlot.objects.filter(
            court=court, date=day, status=TimeSlot.Status.BLOCKED, block_rule__isnull=False
        ).exclude(block_rule_id__in=covered_ids)
        stale.update(status=TimeSlot.Status.AVAILABLE, block_rule=None, block_reason="")
        blocked = 0
        for rule in rules:
            # A slot is covered when it STARTS inside the rule's window — the
            # same half-open [start, end) semantics the pricing bands use.
            updated = TimeSlot.objects.filter(
                court=court,
                date=day,
                start__gte=rule.start_time,
                start__lt=rule.end_time,
                status=TimeSlot.Status.AVAILABLE,
            ).update(
                status=TimeSlot.Status.BLOCKED,
                block_rule=rule,
                block_reason=rule.reason,
            )
            blocked += updated
        return blocked

    @staticmethod
    def materialize(rule, days=None):
        """Pre-write the rule's blocked slots for the next `days` days.

        Only free slots are written; anything sold in the range stays sold.
        """
        days = days if days is not None else BlockService.HORIZON_DAYS
        first = max(timezone.localdate(), rule.start_date)
        last = first + timedelta(days=days)
        if rule.end_date is not None:
            last = min(last, rule.end_date)
        written = 0
        day = first
        while day <= last:
            if rule.covers(day):
                SlotService.generate_day(rule.court, day)
                written += 1
            day += timedelta(days=1)
        return written

    @staticmethod
    def release_rule(rule):
        """Free the slots this rule blocked (and only those)."""
        freed = TimeSlot.objects.filter(
            block_rule=rule, status=TimeSlot.Status.BLOCKED
        ).update(status=TimeSlot.Status.AVAILABLE, block_rule=None, block_reason="")
        return freed

    @staticmethod
    def block_once(court, days, start_time, end_time, reason):
        """One-off block over a date range + time window (C3). No rule row.

        Only free slots flip to BLOCKED; a booked or held slot keeps its
        status and is reported back in `skipped`.
        """
        blocked_ids = []
        skipped = 0
        for day in days:
            SlotService.generate_day(court, day)
            for slot in TimeSlot.objects.filter(
                court=court,
                date=day,
                start__gte=start_time,
                start__lt=end_time,
                status=TimeSlot.Status.AVAILABLE,
            ):
                slot.status = TimeSlot.Status.BLOCKED
                slot.block_reason = reason
                slot.save(update_fields=["status", "block_reason"])
                blocked_ids.append(slot.id)
            skipped += TimeSlot.objects.filter(
                court=court,
                date=day,
                start__gte=start_time,
                start__lt=end_time,
            ).exclude(status__in=[TimeSlot.Status.AVAILABLE, TimeSlot.Status.BLOCKED]).count()
        return blocked_ids, skipped

    @staticmethod
    def conflicts(court, days, start_time, end_time):
        """Bookings already sold inside the range — the ones a block must warn about.

        Cancelled reservations are not conflicts. Overlap is by time-of-day:
        a booking whose [start, end) intersects the block's window on one of
        the target days.
        """
        from apps.bookings.models import Booking

        return list(
            Booking.objects.filter(
                court=court,
                date__in=list(days),
                start_time__lt=end_time,
                end_time__gt=start_time,
            )
            .exclude(status=Booking.Status.CANCELLED)
            .select_related("user")
            .order_by("date", "start_time")
        )
