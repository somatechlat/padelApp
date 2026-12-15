from datetime import date as date_type
from datetime import datetime, timedelta
from datetime import time as dt_time

from django.contrib import messages
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse
from django.utils import timezone
from django.views.generic import TemplateView

from apps.adminpanel.mixins import StaffRequiredMixin
from apps.bookings.config import booking_durations
from apps.bookings.models import Booking
from apps.bookings.services import BookingService
from apps.courts.config import club_config
from apps.courts.models import Court, club_hours
from apps.scheduling.models import SlotBlockRule, TimeSlot
from apps.scheduling.services import BlockService, SlotService
from apps.security.services import log_event

User = get_user_model()

# Views of the calendar (C5). `day` is the original full grid.
VIEWS = ("day", "week", "month", "year")


class CalendarView(StaffRequiredMixin, TemplateView):
    template_name = "adminpanel/calendar.html"

    # ------------------------------------------------------------------ GET
    def get(self, request, *args, **kwargs):
        """JSON lookups the modals need, then the normal page render.

        The manual-booking modal shows only truly free start times and warns
        when a guest email already has an account; the block modal warns about
        bookings inside the range before anything is written. All of it is
        read-only JSON; every write goes through post() below.
        """
        action = request.GET.get("action") or ""
        if action == "lookup_email":
            return self._json_lookup_email(request)
        if action == "free_starts":
            return self._json_free_starts(request)
        if action == "price_preview":
            return self._json_price_preview(request)
        if action == "block_conflicts":
            return self._json_block_conflicts(request)
        return super().get(request, *args, **kwargs)

    def _json_lookup_email(self, request):
        email = (request.GET.get("email") or "").strip().lower()
        user = User.objects.filter(email=email).first() if email else None
        return JsonResponse(
            {
                "exists": user is not None,
                "user_id": user.id if user else None,
                "full_name": user.full_name if user else "",
            }
        )

    def _json_free_starts(self, request):
        """Only really-free start times for one court/date/duration (C8)."""
        from apps.common.timefmt import fmt_time

        day = self._day_from_param(request.GET.get("date", ""))
        court = Court.objects.filter(id=request.GET.get("court_id"), status="active").first()
        try:
            duration = int(request.GET.get("duration_minutes", 60))
        except (ValueError, TypeError):
            duration = 0
        if court is None or duration <= 0 or duration % 30 != 0 or duration > 240:
            return JsonResponse({"detail": "Parametros invalidos."}, status=400)
        SlotService.generate_day(court, day)
        free = {fmt_time(s.start) for s in SlotService.available_slots(court, day)}
        needed = duration // 30
        starts = []
        for start_s in sorted(free):
            hh, mm = map(int, start_s.split(":"))
            ok = True
            for i in range(needed):
                t = dt_time((hh * 60 + mm + 30 * i) // 60 % 24, (hh * 60 + mm + 30 * i) % 60)
                if fmt_time(t) not in free:
                    ok = False
                    break
            if ok:
                starts.append(start_s)
        return JsonResponse({"starts": starts})

    def _json_price_preview(self, request):
        """E1 breakdown for the modal: segments, bands, rates, totals.

        A segment with no admin-configured price refuses the quote with an
        explicit 400 naming the segment — no invented numbers (no fallbacks).
        """
        from apps.pricing.services import PricingConfigurationError

        day = self._day_from_param(request.GET.get("date", ""))
        court = Court.objects.filter(id=request.GET.get("court_id"), status="active").first()
        try:
            duration = int(request.GET.get("duration_minutes", 60))
            players = int(request.GET.get("players", 4))
            start_time = datetime.strptime(request.GET.get("start_time", ""), "%H:%M").time()
        except (ValueError, TypeError):
            return JsonResponse({"detail": "Parametros invalidos."}, status=400)
        if court is None:
            return JsonResponse({"detail": "Cancha invalida."}, status=400)
        try:
            quote = BookingService.quote(court, day, start_time, duration, players)
        except PricingConfigurationError as exc:
            return JsonResponse({"detail": str(exc)}, status=400)
        return JsonResponse(
            {
                "price": str(quote["price"]),
                "per_person": str(quote["per_person"]),
                "players": quote["players"],
                "breakdown": quote["breakdown"],
            }
        )

    def _json_block_conflicts(self, request):
        """Bookings inside a would-be block: the WARN before anything moves."""
        court = Court.objects.filter(id=request.GET.get("court_id")).first()
        if court is None:
            return JsonResponse({"detail": "Cancha invalida."}, status=400)
        try:
            start_time = datetime.strptime(request.GET.get("start_time", ""), "%H:%M").time()
            end_time = datetime.strptime(request.GET.get("end_time", ""), "%H:%M").time()
        except (ValueError, TypeError):
            return JsonResponse({"detail": "Horario invalido."}, status=400)
        days = self._block_days(
            request.GET.get("repeat", "once"),
            self._parse_weekdays(request.GET.getlist("weekdays")),
            request.GET.get("end_date", ""),
        )
        conflicts = BlockService.conflicts(court, days, start_time, end_time)
        return JsonResponse(
            {
                "count": len(conflicts),
                "bookings": [
                    {
                        "date": c.date.isoformat(),
                        "start": c.start_time.strftime("%H:%M"),
                        "who": c.display_name,
                    }
                    for c in conflicts[:10]
                ],
            }
        )

    # ----------------------------------------------------------------- day
    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        day = self._day_from_param(self.request.GET.get("date", ""))
        view = self.request.GET.get("view", "day")
        if view not in VIEWS:
            view = "day"
        ctx["view"] = view
        ctx["day"] = day
        ctx["prev_day"] = day - timedelta(days=1)
        ctx["next_day"] = day + timedelta(days=1)

        courts = Court.objects.filter(status="active").order_by("name")
        ctx["courts"] = courts
        ctx["block_rules"] = SlotBlockRule.objects.select_related("court").filter(active=True)
        ctx["durations"] = booking_durations()
        config = club_config()
        ctx["players_min"] = config["players"]["min"]
        ctx["players_max"] = config["players"]["max"]
        ctx["players_range"] = range(config["players"]["min"], config["players"]["max"] + 1)
        ctx["weekdays"] = [
            (0, "Lunes"),
            (1, "Martes"),
            (2, "Miercoles"),
            (3, "Jueves"),
            (4, "Viernes"),
            (5, "Sabado"),
            (6, "Domingo"),
        ]
        if view == "day":
            self._day_context(ctx, day, courts)
        elif view == "week":
            self._week_context(ctx, day, courts)
        elif view == "month":
            self._month_context(ctx, day, courts)
        else:
            self._year_context(ctx, day)
        ctx["all_users"] = User.objects.filter(status="active").order_by("email")
        return ctx

    def _day_context(self, ctx, day, courts):
        # Generate first: the grid is built from the club's current hours and
        # from what the courts' schedules actually imply for this day, not
        # from rows left over by an earlier schedule.
        for court in courts:
            SlotService.generate_day(court, day)
        slots = TimeSlot.objects.filter(date=day).order_by("start")
        grid = {}
        for s in slots:
            grid.setdefault(s.start, {})[s.court_id] = s
        bookings = Booking.objects.filter(date=day).select_related("user")
        # E3: "PAGADO" where money was actually captured/confirmed.
        paid_ids = set(
            self._paid_booking_ids([b.id for b in bookings])
        )
        for b in bookings:
            b.paid = b.id in paid_ids
        by_start = {}
        for b in bookings:
            by_start.setdefault(b.start_time, []).append(b)
        open_at, close_at = club_hours()
        ctx["slot_open"] = open_at
        ctx["slot_close"] = close_at
        open_minutes = open_at.hour * 60 + open_at.minute
        close_minutes = close_at.hour * 60 + close_at.minute
        # Narrowing the club hours must not hide a booking that was already
        # sold outside the new window: stretch the grid over both.
        for b in bookings:
            start_minutes = b.start_time.hour * 60 + b.start_time.minute
            end_minutes = start_minutes + (b.duration_minutes or 0)
            open_minutes = min(open_minutes, start_minutes)
            close_minutes = max(close_minutes, end_minutes)
        ctx["rows"] = []
        minutes = open_minutes
        while minutes < close_minutes:
            time = dt_time(minutes // 60, minutes % 60)
            cells = []
            for court in courts:
                slot = grid.get(time, {}).get(court.id)
                day_bookings = [b for b in by_start.get(time, []) if b.court_id == court.id]
                cells.append((slot, day_bookings))
            ctx["rows"].append((time, cells))
            minutes += 30

    @staticmethod
    def _paid_booking_ids(booking_ids):
        from apps.payments.models import Payment

        if not booking_ids:
            return []
        return Payment.objects.filter(
            booking_id__in=booking_ids, status__in=("captured", "confirmed")
        ).values_list("booking_id", flat=True)

    # ---------------------------------------------------------------- week
    def _week_context(self, ctx, day, courts):
        week_start = day - timedelta(days=day.weekday())
        days = [week_start + timedelta(days=i) for i in range(7)]
        self._generate_days(courts, days)
        booking_counts, blocked_counts = self._counts(days)
        ctx["week_start"] = week_start
        ctx["week_end"] = days[-1]
        ctx["prev_week"] = week_start - timedelta(days=7)
        ctx["next_week"] = week_start + timedelta(days=7)
        ctx["week_days"] = [
            {
                "date": d,
                "label": d.strftime("%a %d/%m"),
                "bookings": booking_counts.get(d, 0),
                "blocked": blocked_counts.get(d, 0),
                "is_today": d == timezone.localdate(),
            }
            for d in days
        ]

    # --------------------------------------------------------------- month
    def _month_context(self, ctx, day, courts):
        first = day.replace(day=1)
        next_month = (first + timedelta(days=32)).replace(day=1)
        last = next_month - timedelta(days=1)
        grid_start = first - timedelta(days=first.weekday())
        grid_end = last + timedelta(days=6 - last.weekday())
        days = [grid_start + timedelta(days=i) for i in range((grid_end - grid_start).days + 1)]
        self._generate_days(courts, days)
        booking_counts, blocked_counts = self._counts(days)
        weeks = []
        for i in range(0, len(days), 7):
            week = []
            for d in days[i : i + 7]:
                week.append(
                    {
                        "date": d,
                        "day_num": d.day,
                        "in_month": d.month == first.month,
                        "bookings": booking_counts.get(d, 0),
                        "blocked": blocked_counts.get(d, 0),
                        "is_today": d == timezone.localdate(),
                    }
                )
            weeks.append(week)
        ctx["month_label"] = first.strftime("%B %Y").capitalize()
        ctx["prev_month"] = (first - timedelta(days=1)).replace(day=1)
        ctx["next_month"] = next_month
        ctx["month_weeks"] = weeks

    # ---------------------------------------------------------------- year
    def _year_context(self, ctx, day):
        from django.db.models import Count

        year = day.year
        bookings_by_month = dict(
            Booking.objects.filter(date__year=year)
            .values("date__month")
            .annotate(total=Count("id"))
            .values_list("date__month", "total")
        )
        months = []
        for month in range(1, 13):
            months.append(
                {
                    "number": month,
                    "label": date_type(year, month, 1).strftime("%B").capitalize(),
                    "bookings": bookings_by_month.get(month, 0),
                }
            )
        ctx["year"] = year
        ctx["prev_year"] = year - 1
        ctx["next_year"] = year + 1
        ctx["months"] = months

    # ------------------------------------------------------------- helpers
    @staticmethod
    def _generate_days(courts, days):
        for day in days:
            if day < timezone.localdate():
                continue
            for court in courts:
                SlotService.generate_day(court, day)

    @staticmethod
    def _counts(days):
        from django.db.models import Count

        booking_counts = dict(
            Booking.objects.filter(date__in=days)
            .values("date")
            .annotate(c=Count("id"))
            .values_list("date", "c")
        )
        blocked_counts = dict(
            TimeSlot.objects.filter(date__in=days, status=TimeSlot.Status.BLOCKED)
            .values("date")
            .annotate(c=Count("id"))
            .values_list("date", "c")
        )
        return booking_counts, blocked_counts

    @staticmethod
    def _day_from_param(day_param):
        if day_param:
            try:
                return datetime.strptime(day_param, "%Y-%m-%d").date()
            except ValueError:
                pass
        return timezone.localdate()

    def post(self, request, *args, **kwargs):
        action = request.POST.get("action") or ""
        handler = getattr(self, f"_action_{action}", None)
        if handler is None:
            messages.error(request, "Accion no valida.")
        else:
            handler(request)

        day_param = request.POST.get("date", "")
        view_param = request.POST.get("view", "")
        redirect_url = reverse("adminpanel:calendar")
        params = []
        if day_param:
            params.append(f"date={day_param}")
        if view_param and view_param != "day":
            params.append(f"view={view_param}")
        if params:
            redirect_url += "?" + "&".join(params)
        return redirect(redirect_url)

    def _action_block_slot(self, request):
        slot = get_object_or_404(TimeSlot, id=request.POST.get("slot_id"))
        if slot.status == "available":
            slot.status = "blocked"
            slot.block_reason = (request.POST.get("reason") or "").strip() or "Bloqueo"
            slot.save()
            messages.success(request, f"Horario {slot.start} bloqueado en {slot.court.name}.")
            log_event(request.user, "admin.slot_block", "TimeSlot", slot.id)
        else:
            messages.error(request, "No se puede bloquear un horario en uso.")

    def _action_unblock_slot(self, request):
        slot = get_object_or_404(TimeSlot, id=request.POST.get("slot_id"))
        if slot.status == "blocked":
            slot.status = "available"
            slot.block_reason = ""
            slot.block_rule = None
            slot.save()
            messages.success(request, f"Horario {slot.start} desbloqueado en {slot.court.name}.")
            log_event(request.user, "admin.slot_unblock", "TimeSlot", slot.id)

    def _action_cancel_booking(self, request):
        booking = get_object_or_404(Booking, id=request.POST.get("booking_id"))
        try:
            # BookingService.cancel, not booking.transition_to: the service is
            # what frees the BookingSlot/TimeSlot rows and tells the customer.
            # Calling transition_to directly flipped the status but left the
            # court still marked booked, so the slot stayed unbookable, and the
            # player was never told their reservation had been cancelled.
            BookingService.cancel(booking)
            messages.success(request, f"Reserva de {booking.user.email} cancelada.")
            log_event(request.user, "admin.booking_cancel", "Booking", booking.id)
        except ValueError as exc:
            messages.error(request, str(exc))

    def _action_mark_noshow(self, request):
        booking = get_object_or_404(Booking, id=request.POST.get("booking_id"))
        try:
            # BookingService.mark_no_show, not booking.transition_to: the
            # service is what sends the no_show_penalty notification. Calling
            # transition_to directly flipped the status and left the customer
            # never told they had been charged a no-show penalty.
            BookingService.mark_no_show(booking)
            messages.success(request, f"Reserva de {booking.user.email} marcada como no-show.")
            log_event(request.user, "admin.booking_noshow", "Booking", booking.id)
        except ValueError as exc:
            messages.error(request, str(exc))

    # ------------------------------------------------------ manual booking
    def _action_create_booking(self, request):
        """C6/C6c/C7/C8: manual booking, registered or unregistered player.

        Unregistered ("CLIENTE NO REGISTRADO") reveals NOMBRE COMPLETO /
        TELÉFONO / CORREO: validated here (name >= 2, phone required, valid
        email), an existing account for that email is LINKED to the booking
        (and the modal said so up front), otherwise a lightweight guest
        account is created — unusable password, unverified, it cannot log in
        until it is verified. The policy is marked accepted at the counter (F8)
        and the price comes from the same multi-band quote as the app (E1).
        """
        day_param = request.POST.get("date", "")
        time_str = request.POST.get("start_time", "")
        try:
            duration = int(request.POST.get("duration", 60))
        except (ValueError, TypeError):
            messages.error(request, "Duracion invalida.")
            return
        allowed_durations = booking_durations()
        if duration not in allowed_durations:
            messages.error(
                request, f"Duracion invalida. Opciones: {', '.join(map(str, allowed_durations))}."
            )
            return
        try:
            players = int(request.POST.get("players") or 1)
        except (ValueError, TypeError):
            players = 1
        config = club_config()["players"]
        if players < config["min"] or players > config["max"]:
            messages.error(
                request,
                f"Numero de jugadores invalido ({config['min']}-{config['max']}).",
            )
            return
        court = get_object_or_404(Court, id=request.POST.get("court_id"))
        try:
            date_val = datetime.strptime(day_param, "%Y-%m-%d").date()
            start_time_val = datetime.strptime(time_str, "%H:%M").time()
        except (ValueError, TypeError):
            messages.error(request, "Fecha u hora invalida.")
            return

        # C7: WhatsApp and Llamada are checkboxes — one, both or neither
        # (neither = a walk-in at the counter). Stored as channel flags.
        flags = []
        if request.POST.get("channel_whatsapp"):
            flags.append("whatsapp")
        if request.POST.get("channel_llamada"):
            flags.append("llamada")
        channel = ",".join(flags) if flags else "mostrador"

        guest = None
        if request.POST.get("guest_mode") == "1":
            guest = {
                "full_name": (request.POST.get("guest_full_name") or "").strip(),
                "phone": (request.POST.get("guest_phone") or "").strip(),
                "email": (request.POST.get("guest_email") or "").strip().lower(),
            }
            error = self._validate_guest(guest)
            if error:
                messages.error(request, error)
                return
            user, linked = BookingService.resolve_guest(
                guest["full_name"], guest["phone"], guest["email"]
            )
            if linked:
                messages.info(
                    request,
                    f"El correo {guest['email']} ya tiene cuenta: la reserva quedo "
                    f"vinculada a esa cuenta.",
                )
        else:
            user_id = (request.POST.get("user_id") or "").strip()
            if not user_id:
                messages.error(
                    request,
                    "Seleccione un cliente o marque 'CLIENTE NO REGISTRADO'.",
                )
                return
            user = get_object_or_404(User, id=user_id)

        # Only truly free start times are offered (C8); hold() re-checks under
        # lock, so a raced or hand-crafted POST still cannot double-book.
        # Go through the service, never Booking.objects.create: `hold` is the
        # only path that locks the TimeSlot rows and `confirm` then flips them
        # to BOOKED and sends the user + admin notifications.
        try:
            booking = BookingService.hold(
                user,
                court,
                date_val,
                start_time_val,
                duration,
                players,
                channel=channel,
                guest=guest,
                policy_accepted=True,  # F8: accepted at the counter
            )
            BookingService.confirm(booking)
        except ValueError as exc:
            messages.error(request, str(exc))
            return
        messages.success(
            request,
            f"Reserva manual creada #{booking.id} para {booking.display_name} "
            f"— ${booking.price} ({booking.players} jugadores, canal: "
            f"{booking.channel_display}).",
        )
        log_event(request.user, "admin.booking_create", "Booking", booking.id)

    @staticmethod
    def _validate_guest(guest):
        """C8 guest validations. Returns an error message or None."""
        if len(guest["full_name"]) < 2:
            return "El nombre del cliente debe tener al menos 2 caracteres."
        if not guest["phone"]:
            return "El telefono del cliente es obligatorio."
        try:
            validate_email(guest["email"])
        except ValidationError:
            return "El correo del cliente no es valido."
        return None

    # ------------------------------------------------------- academia block
    def _action_create_block(self, request):
        """C2–C4: "Bloquear / Academia" — one-off or weekly recurring.

        SAFETY: a booking inside the range is NEVER deleted or moved. Without
        explicit confirmation (`force=1`) the action refuses and warns; with it,
        only free slots are blocked and the untouched reservations are counted
        in the success message.
        """
        court = get_object_or_404(Court, id=request.POST.get("court_id"))
        reason = (request.POST.get("reason") or "").strip() or "Academia"
        repeat = request.POST.get("repeat") or "once"
        try:
            start_time = datetime.strptime(request.POST.get("start_time", ""), "%H:%M").time()
            end_time = datetime.strptime(request.POST.get("end_time", ""), "%H:%M").time()
        except (ValueError, TypeError):
            messages.error(request, "Horario invalido. Use HH:MM.")
            return
        if end_time <= start_time:
            messages.error(request, "La hora de fin debe ser posterior a la de inicio.")
            return
        weekdays = self._parse_weekdays(request.POST.getlist("weekdays"))
        if not weekdays:
            messages.error(request, "Seleccione al menos un dia de la semana.")
            return
        days = self._block_days(repeat, weekdays, request.POST.get("end_date", ""))
        if not days:
            messages.error(request, "El rango de fechas no tiene dias que bloquear.")
            return

        conflicts = BlockService.conflicts(court, days, start_time, end_time)
        if conflicts and request.POST.get("force") != "1":
            summary = ", ".join(
                f"{c.date:%d/%m} {c.start_time:%H:%M} ({c.display_name})"
                for c in conflicts[:5]
            )
            messages.warning(
                request,
                f"AVISO: ya hay {len(conflicts)} reserva(s) en ese rango: {summary}. "
                "NO se modificara ninguna reserva. Marque 'Entiendo, mantener las "
                "reservas' y envie de nuevo para bloquear solo el horario libre.",
            )
            return

        if repeat == "weekly":
            rule = SlotBlockRule.objects.create(
                court=court,
                reason=reason,
                weekdays=weekdays,
                start_time=start_time,
                end_time=end_time,
                end_date=self._parse_optional_date(request.POST.get("end_date", "")),
                created_by=request.user,
            )
            written = BlockService.materialize(rule)
            messages.success(
                request,
                f"Bloqueo '{reason}' repetido cada {rule.weekdays_display} en "
                f"{court.name} ({start_time:%H:%M}–{end_time:%H:%M}) — {written} dia(s) "
                f"bloqueados.",
            )
            log_event(request.user, "admin.block_rule_create", "SlotBlockRule", rule.id)
        else:
            blocked_ids, skipped = BlockService.block_once(
                court, days, start_time, end_time, reason
            )
            messages.success(
                request,
                f"Bloqueo '{reason}' aplicado en {court.name} el "
                f"{', '.join(f'{d:%d/%m}' for d in days)} ({len(blocked_ids)} franja(s)).",
            )
            log_event(request.user, "admin.slot_block_range", "Court", court.id)

        if conflicts:
            messages.info(
                request,
                f"{len(conflicts)} reserva(s) se mantienen intactas, tal como fueron vendidas.",
            )

    def _action_delete_block_rule(self, request):
        """Remove a recurring block from the calendar: frees its slots."""
        rule = get_object_or_404(SlotBlockRule, id=request.POST.get("rule_id"))
        freed = BlockService.release_rule(rule)
        label = f"{rule.reason} ({rule.court.name}, {rule.weekdays_display})"
        rule.delete()
        messages.success(
            request, f"Bloqueo {label} eliminado — {freed} franja(s) liberada(s)."
        )
        log_event(request.user, "admin.block_rule_delete", "SlotBlockRule", rule.id)

    @staticmethod
    def _parse_weekdays(raw_list):
        days = []
        for raw in raw_list:
            try:
                day_num = int(raw)
            except (TypeError, ValueError):
                continue
            if 0 <= day_num <= 6 and day_num not in days:
                days.append(day_num)
        return sorted(days)

    @staticmethod
    def _parse_optional_date(raw):
        raw = (raw or "").strip()
        if not raw:
            return None
        try:
            return datetime.strptime(raw, "%Y-%m-%d").date()
        except ValueError:
            return None

    @staticmethod
    def _block_days(repeat, weekdays, end_date_raw):
        """Concrete dates a block touches.

        * once: the NEXT occurrence of each checked weekday (today or later)
          — "solo esta vez" never spreads into the following weeks;
        * weekly: every covered date inside the materialization horizon,
          bounded by the optional end date ("hasta").
        """
        today = timezone.localdate()
        if repeat == "weekly":
            horizon = today + timedelta(days=BlockService.HORIZON_DAYS)
            end_date = CalendarView._parse_optional_date(end_date_raw)
            if end_date is not None:
                horizon = min(horizon, end_date)
            return [
                today + timedelta(days=i)
                for i in range((horizon - today).days + 1)
                if (today + timedelta(days=i)).weekday() in weekdays
            ]
        days = []
        for weekday in weekdays:
            offset = (weekday - today.weekday()) % 7
            days.append(today + timedelta(days=offset))
        return sorted(days)
