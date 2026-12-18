from datetime import datetime, time, timedelta
from decimal import Decimal

from django.db import transaction
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from apps.bookings.models import (
    CHANNEL_APP,
    CHANNEL_VALUES,
    Booking,
    BookingSlot,
)
from apps.pricing.services import TariffService
from apps.scheduling.models import BookingHold, TimeSlot
from apps.scheduling.services import SlotService

SLOT_MINUTES = 30
HOLD_MINUTES = 10
MAX_HOLDS_PER_USER = 5


def normalize_channel(value):
    """Whatever the request sent -> canonical CSV of channel flags.

    Accepts a single flag ("whatsapp"), a CSV/iterable ("whatsapp,llamada")
    and ignores unknown tokens. Unknown-only input falls back to "app"; a
    counter booking with no checkbox is "mostrador" (decided in the view).
    """
    if value in (None, ""):
        return CHANNEL_APP
    if isinstance(value, str):
        parts = value.replace(";", ",").split(",")
    else:
        parts = list(value)
    flags = {str(part).strip().lower() for part in parts}
    ordered = [flag for flag in CHANNEL_VALUES if flag in flags]
    return ",".join(ordered) if ordered else CHANNEL_APP


class BookingService:
    @staticmethod
    def preview(court, day, start_time, duration_minutes, players=1):
        return TariffService.compute(court, day, duration_minutes, start_time, players)

    @staticmethod
    def quote(court, day, start_time, duration_minutes, players=1, players_assumed=False):
        """Full multi-band quote: price, per_person and the 30-min breakdown.

        E1: every 30-minute segment is priced by its own band; a booking that
        crosses bands is the sum of its segments. ``players_assumed=True``
        records that the request carried no party size and the published app
        (build 13) default of 4 shares was applied — the caller says so in the
        response instead of hiding it.
        """
        return TariffService.quote(
            court, day, start_time, duration_minutes, players, players_assumed
        )

    @staticmethod
    def resolve_guest(full_name, phone, email):
        """(user, linked_existing) for a counter booking of an unregistered player.

        An email that already has an account is LINKED to it (C6c) — nothing
        about that account is rewritten. Otherwise a lightweight guest client
        account is created: unusable password, unverified email, role cliente.
        Login already refuses unverified users, so a guest cannot sign in
        until the address is verified; no permission is weakened.
        """
        from django.contrib.auth import get_user_model

        User = get_user_model()
        email = (email or "").strip().lower()
        existing = User.objects.filter(email=email).first()
        if existing is not None:
            return existing, True
        first, _, last = (full_name or "").strip().partition(" ")
        guest = User(
            email=email,
            full_name=(full_name or "").strip(),
            first_name=first,
            last_name=last,
            phone=(phone or "").strip(),
            role="cliente",
            email_verified=False,
        )
        guest.set_unusable_password()
        guest.save()
        return guest, False

    @staticmethod
    def hold(
        user,
        court,
        day,
        start_time,
        duration_minutes,
        players=1,
        channel=CHANNEL_APP,
        guest=None,
        policy_accepted=False,
    ):
        start_time = (
            time.fromisoformat(str(start_time)) if isinstance(start_time, str) else start_time
        )
        now = timezone.localtime()
        start_dt = timezone.make_aware(
            datetime.combine(day, start_time), timezone.get_current_timezone()
        )
        if day < now.date() or (day == now.date() and start_dt <= now):
            raise ValueError(_("La hora ya paso"))

        with transaction.atomic():
            # Limit is per BOOKING (one checkout), never per 30-min slot row.
            # Counting slot-level holds made a single 120-min booking (4 slots)
            # trip "Limite de reservas temporales superado" immediately.
            hold_minutes, max_holds = BookingService._hold_settings()
            active_holds = (
                BookingHold.objects.filter(user=user, expires_at__gt=timezone.now())
                .values("slot__bookings__booking_id")
                .distinct()
                .count()
            )
            if active_holds >= max_holds:
                raise ValueError(_("Limite de reservas temporales superado"))

            SlotService.generate_day(court, day)
            slots = list(SlotService.slots_in_range(court, day, start_time, duration_minutes))
            if len(slots) < duration_minutes // SLOT_MINUTES:
                raise ValueError(_("Horario no disponible"))
            locked = list(
                TimeSlot.objects.select_for_update()
                .filter(id__in=[s.id for s in slots])
                .order_by("start")
            )
            if any(s.status != TimeSlot.Status.AVAILABLE for s in locked):
                raise ValueError(_("La cancha no esta disponible en ese horario"))

            quote = TariffService.quote(court, day, start_time, duration_minutes, players)
            booking = Booking.objects.create(
                user=user,
                court=court,
                date=day,
                start_time=start_time,
                end_time=(
                    datetime.combine(day, start_time) + timedelta(minutes=duration_minutes)
                ).time(),
                duration_minutes=duration_minutes,
                players=players,
                price=quote["price"],
                price_breakdown=quote["breakdown"],
                channel=normalize_channel(channel),
                policy_accepted=bool(policy_accepted),
                policy_accepted_at=timezone.now() if policy_accepted else None,
                guest_name=(guest or {}).get("full_name", "") or "",
                guest_phone=(guest or {}).get("phone", "") or "",
                guest_email=(guest or {}).get("email", "") or "",
            )
            BookingSlot.objects.bulk_create([BookingSlot(booking=booking, slot=s) for s in locked])
            TimeSlot.objects.filter(id__in=[s.id for s in locked]).update(
                status=TimeSlot.Status.HELD
            )
            for slot in locked:
                BookingHold.objects.create(
                    court=court,
                    slot=slot,
                    user=user,
                    expires_at=timezone.now() + timedelta(minutes=hold_minutes),
                )
        from apps.security.services import log_event

        log_event(user, "booking.hold", "Booking", booking.id, after={"price": str(booking.price)})
        return booking

    @staticmethod
    def _hold_settings():
        """(hold_minutes, max_holds_per_user) from the active policy, with defaults."""
        from apps.policies.models import CancellationPolicy

        policy = CancellationPolicy.objects.filter(active=True).order_by("-id").first()
        if policy is None:
            return HOLD_MINUTES, MAX_HOLDS_PER_USER
        hold_minutes = policy.hold_minutes or HOLD_MINUTES
        max_holds = getattr(policy, "max_holds_per_user", 0) or MAX_HOLDS_PER_USER
        return hold_minutes, max_holds

    @staticmethod
    def confirm(booking):
        with transaction.atomic():
            booking_slots = list(booking.slots.select_related("slot").all())
            if any(s.slot.status != TimeSlot.Status.HELD for s in booking_slots):
                raise ValueError(_("Las franjas ya no estan disponibles"))
            slot_ids = [s.slot_id for s in booking_slots]
            TimeSlot.objects.filter(id__in=slot_ids).update(status=TimeSlot.Status.BOOKED)
            BookingHold.objects.filter(slot_id__in=slot_ids).delete()
            booking.transition_to(Booking.Status.CONFIRMED)
        from apps.security.services import log_event

        log_event(booking.user, "booking.confirm", "Booking", booking.id)
        from apps.common.timefmt import fmt_date, fmt_time
        from apps.notifications.tasks import notify_admins_task, notify_task

        # C6b: the confirmation reaches the customer's own email — including
        # unregistered players, whose guest account carries the address given
        # at the counter. Context is rich on purpose (court, date, time,
        # duration, players, price and the per-band breakdown) so the mail can
        # show what was sold and at which rates; the body templates live in
        # apps/notifications.
        per_person = (booking.price / max(booking.players, 1)).quantize(Decimal("0.01"))
        notify_task.delay(
            booking.user_id,
            "booking_confirmed",
            "",
            "",
            {
                "court": booking.court.name,
                "date": fmt_date(booking.date),
                "time": fmt_time(booking.start_time),
                "duration": booking.duration_minutes,
                "players": booking.players,
                "price": str(booking.price),
                "per_person": str(per_person),
                "breakdown": booking.price_breakdown or [],
                "booking_id": booking.id,
            },
        )
        # Admin alert: push + email on every confirmed reservation.
        notify_admins_task.delay(
            "admin_booking_created",
            {
                "user": booking.user.email,
                "court": booking.court.name,
                "date": fmt_date(booking.date),
                "time": fmt_time(booking.start_time),
                "duration": booking.duration_minutes,
                "booking_id": booking.id,
            },
        )
        return booking

    @staticmethod
    def cancel(booking):
        with transaction.atomic():
            slot_ids = list(booking.slots.values_list("slot_id", flat=True))
            # Free the BookingSlot rows so the slots can be booked again
            # (uniq_slot_booked_once would otherwise block a re-booking).
            booking.slots.all().delete()
            TimeSlot.objects.filter(id__in=slot_ids).update(status=TimeSlot.Status.AVAILABLE)
            BookingHold.objects.filter(slot_id__in=slot_ids).delete()
            booking.transition_to(Booking.Status.CANCELLED)
        from apps.security.services import log_event

        log_event(booking.user, "booking.cancel", "Booking", booking.id)
        from apps.common.timefmt import fmt_date, fmt_time
        from apps.notifications.tasks import notify_task

        notify_task.delay(
            booking.user_id,
            "booking_cancelled",
            "",
            "",
            {
                "court": booking.court.name,
                "date": fmt_date(booking.date),
                "time": fmt_time(booking.start_time),
                "booking_id": booking.id,
            },
        )
        # F10: the club staff must learn about EVERY cancellation — user,
        # counter (admin/calendar) or the automatic expiry task — by email,
        # same as the sales alerts (admins have no app).
        from apps.notifications.tasks import notify_admins_task

        notify_admins_task.delay(
            "admin_booking_cancelled",
            {
                "user": booking.user.email,
                "court": booking.court.name,
                "date": fmt_date(booking.date),
                "time": fmt_time(booking.start_time),
                "booking_id": booking.id,
            },
        )
        return booking

    @staticmethod
    def mark_no_show(booking):
        booking.transition_to(Booking.Status.NO_SHOW)
        from apps.security.services import log_event

        log_event(booking.user, "booking.no_show", "Booking", booking.id)
        from apps.common.timefmt import fmt_date, fmt_time
        from apps.notifications.tasks import notify_task

        notify_task.delay(
            booking.user_id,
            "no_show_penalty",
            "",
            "",
            {
                "court": booking.court.name,
                "date": fmt_date(booking.date),
                "time": fmt_time(booking.start_time),
                "amount": f"${booking.price}",
                "booking_id": booking.id,
            },
        )
        return booking
