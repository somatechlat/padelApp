from datetime import timedelta

from django.db.models import Count, Sum

from apps.bookings.models import Booking
from apps.payments.models import Payment

CAPTURED = ("captured", "confirmed")

# C10: booking channels (C7). One booking may carry several (whatsapp +
# llamada can both be ticked) and each mark is counted — decided 2026-12-15.
CHANNEL_KEYS = ("app", "whatsapp", "llamada", "mostrador")
# C10: bookings without a recognizable channel land in this bucket and are
# shown as "Sin Canal" in the dashboard — never folded into another channel
# and never hidden (operator rule: NO SILENT FALLBACKS).
SIN_CANAL = "sin_canal"


class ReportService:
    @staticmethod
    def _paid_filter(start, end):
        return Payment.objects.filter(
            status__in=CAPTURED, created_at__date__gte=start, created_at__date__lte=end
        )

    @staticmethod
    def revenue_by_period(start, end, period="day"):
        query = ReportService._paid_filter(start, end)
        key = {
            "day": "created_at__date",
            "week": "created_at__week",
            "month": "created_at__month",
            "year": "created_at__year",
        }.get(period, "created_at__date")
        rows = query.values(key).annotate(total=Sum("amount")).order_by(key)
        return [{"period": r[key], "total": float(r["total"])} for r in rows]

    @staticmethod
    def revenue_by_court(start, end):
        rows = (
            ReportService._paid_filter(start, end)
            .values("booking__court__name")
            .annotate(total=Sum("amount"))
            .order_by("-total")
        )
        return [{"court": r["booking__court__name"], "total": float(r["total"])} for r in rows]

    @staticmethod
    def revenue_by_method(start, end):
        rows = (
            ReportService._paid_filter(start, end)
            .values("method")
            .annotate(total=Sum("amount"))
            .order_by("method")
        )
        return [{"method": r["method"], "total": float(r["total"])} for r in rows]

    @staticmethod
    def occupancy_percentage(start, end):
        from apps.scheduling.models import TimeSlot

        slots = TimeSlot.objects.filter(date__gte=start, date__lte=end)
        total = slots.count()
        booked = slots.filter(status__in=("booked", "held", "blocked")).count()
        return {
            "booked": booked,
            "total": total,
            "pct": round(booked * 100 / total, 1) if total else 0.0,
        }

    @staticmethod
    def top_customers(start, end, limit=10):
        rows = (
            ReportService._paid_filter(start, end)
            .values("user__email")
            .annotate(revenue=Sum("amount"), bookings=Count("booking", distinct=True))
            .order_by("-revenue")[:limit]
        )
        return [
            {"email": r["user__email"], "revenue": float(r["revenue"]), "bookings": r["bookings"]}
            for r in rows
        ]

    @staticmethod
    def cancellation_rate(start, end):
        bookings = Booking.objects.filter(date__gte=start, date__lte=end)
        total = bookings.count()
        cancelled = bookings.filter(status=Booking.Status.CANCELLED).count()
        pct = round(cancelled * 100 / total, 1) if total else 0.0
        return {"cancelled": cancelled, "total": total, "pct": pct}

    @staticmethod
    def no_show_rate(start, end):
        bookings = Booking.objects.filter(date__gte=start, date__lte=end)
        total = bookings.count()
        no_show = bookings.filter(status=Booking.Status.NO_SHOW).count()
        pct = round(no_show * 100 / total, 1) if total else 0.0
        return {"no_show": no_show, "total": total, "pct": pct}

    # --- C10: bookings per channel ---------------------------------------

    @staticmethod
    def bookings_by_channel(queryset):
        """Count bookings per channel (C10), defensively.

        ``Booking.channel`` arrives with the reservations work and its final
        shape may be a single choice, a comma-joined multi-flag, or separate
        ``channel_<name>`` booleans; all three are handled, and when several
        flags are marked the booking counts in each of them.

        Operator rule (NO SILENT FALLBACKS): a booking with no recognizable
        channel — empty value, unknown flags, or a model without the field at
        all — is counted explicitly under ``sin_canal`` and shown as "Sin
        Canal" in the dashboard. It is never folded into ``app`` and never
        dropped.

        When the model ships its own ``channel_counts`` (the canonical counter
        for the multi-flag shape) this defers to it for the four channels, so
        the dashboard and the model can never disagree.
        """
        counts = {key: 0 for key in CHANNEL_KEYS}
        counts[SIN_CANAL] = 0
        model = queryset.model

        def has_field(name):
            try:
                model._meta.get_field(name)
            except Exception:
                return False
            return True

        def count_flags(flags):
            matched = [flag for flag in flags if flag in CHANNEL_KEYS]
            if matched:
                for flag in matched:
                    counts[flag] += 1
            else:
                counts[SIN_CANAL] += 1

        counter = getattr(model, "channel_counts", None)
        if callable(counter) and has_field("channel"):
            for key, value in counter(queryset).items():
                if key in CHANNEL_KEYS:
                    counts[key] = value
            # The canonical counter never sees the flagless bookings: those are
            # the explicit "sin canal" bucket.
            for value in queryset.values_list("channel", flat=True):
                flags = [part.strip().lower() for part in str(value or "").split(",")]
                if not any(flag in CHANNEL_KEYS for flag in flags):
                    counts[SIN_CANAL] += 1
            return counts

        flag_fields = [f"channel_{key}" for key in CHANNEL_KEYS if has_field(f"channel_{key}")]
        if flag_fields:
            for row in queryset.values_list(*flag_fields):
                count_flags(
                    field.removeprefix("channel_")
                    for index, field in enumerate(flag_fields)
                    if row[index]
                )
            return counts

        if has_field("channel"):
            for value in queryset.values_list("channel", flat=True):
                count_flags(part.strip().lower() for part in str(value or "").split(","))
            return counts

        # No channel field at all: every booking is explicitly "sin canal".
        counts[SIN_CANAL] = queryset.count()
        return counts

    @staticmethod
    def users_by_channel(queryset):
        """Distinct users per channel (C10) — "cuántos usuarios reservaron por
        WhatsApp / Llamada / …". Same channel parsing as ``bookings_by_channel``:
        a multi-flag booking counts its user in every marked channel and a
        booking with no recognizable channel lands in ``sin_canal``.
        """
        buckets = {key: set() for key in CHANNEL_KEYS}
        buckets[SIN_CANAL] = set()
        model = queryset.model
        try:
            model._meta.get_field("channel")
        except Exception:
            # No channel field at all: everyone is explicitly "sin canal".
            buckets[SIN_CANAL] = {
                user_id for user_id in queryset.values_list("user_id", flat=True)
            }
            return {key: len(ids) for key, ids in buckets.items()}
        for value, user_id in queryset.values_list("channel", "user_id"):
            flags = [part.strip().lower() for part in str(value or "").split(",")]
            matched = [flag for flag in flags if flag in CHANNEL_KEYS]
            if matched:
                for flag in matched:
                    buckets[flag].add(user_id)
            else:
                buckets[SIN_CANAL].add(user_id)
        return {key: len(ids) for key, ids in buckets.items()}

    # --- H3: court usage and time-band peaks ------------------------------

    @staticmethod
    def court_hours(start, end):
        """Rental hours and booking count per court (H3).

        Every booking that kept its slot counts (all statuses except
        cancelled) — a no-show still held the court.
        """
        rows = (
            Booking.objects.filter(date__gte=start, date__lte=end)
            .exclude(status=Booking.Status.CANCELLED)
            .values("court__name")
            .annotate(minutes=Sum("duration_minutes"), bookings=Count("id"))
            .order_by("-minutes", "court__name")
        )
        return [
            {
                "court": row["court__name"] or "",
                "bookings": row["bookings"],
                "hours": round((row["minutes"] or 0) / 60, 1),
            }
            for row in rows
        ]

    @staticmethod
    def hot_cold_courts(start, end, limit=3):
        """Most- and least-used courts by rental hours (H3)."""
        rows = ReportService.court_hours(start, end)
        hot = sorted(rows, key=lambda r: (-r["hours"], r["court"]))[:limit]
        cold = sorted(rows, key=lambda r: (r["hours"], r["court"]))[:limit]
        return {"hot": hot, "cold": cold}

    @staticmethod
    def booking_peaks(start, end):
        """Booking peaks per hourly band (H3).

        Bands cover the club day (``Venue.daily_open`` … ``daily_close``).
        For each band: the total across the range and the busiest
        (``max``) and quietest (``min``) day — the "topes máximos/mínimos por
        franja horaria". ``peak_band``/``quiet_band`` flag the busiest and
        quietest bands overall.
        """
        from collections import defaultdict

        from apps.courts.models import club_hours

        open_at, close_at = club_hours()
        first_hour = getattr(open_at, "hour", 6) or 6
        last_hour = getattr(close_at, "hour", 22)
        if last_hour <= first_hour:
            last_hour = 24

        per_band = defaultdict(lambda: defaultdict(int))
        for day, start_time in (
            Booking.objects.filter(date__gte=start, date__lte=end)
            .exclude(status=Booking.Status.CANCELLED)
            .values_list("date", "start_time")
        ):
            hour = getattr(start_time, "hour", None)
            if hour is not None:
                per_band[hour][day] += 1

        days = [start + timedelta(days=i) for i in range((end - start).days + 1)]
        bands = []
        for hour in range(first_hour, last_hour):
            daily = [(day, per_band[hour].get(day, 0)) for day in days]
            total = sum(count for _day, count in daily)
            max_day, max_count = max(daily, key=lambda item: item[1], default=(None, 0))
            min_day, min_count = min(daily, key=lambda item: item[1], default=(None, 0))
            bands.append(
                {
                    "band": f"{hour:02d}:00-{(hour + 1) % 24:02d}:00",
                    "total": total,
                    "max": {"date": max_day, "count": max_count},
                    "min": {"date": min_day, "count": min_count},
                }
            )

        peak_band = max(bands, key=lambda band: band["total"], default=None)
        quiet_band = min(bands, key=lambda band: band["total"], default=None)
        return {"bands": bands, "peak_band": peak_band, "quiet_band": quiet_band}

    @staticmethod
    def revenue_csv(rows, headers):
        import csv
        from io import StringIO

        buf = StringIO()
        writer = csv.writer(buf)
        writer.writerow(headers)
        for row in rows:
            writer.writerow(row)
        return buf.getvalue()

    @staticmethod
    def revenue_pdf(title, rows, headers):
        from io import BytesIO

        from reportlab.lib import colors
        from reportlab.lib.pagesizes import A4
        from reportlab.lib.styles import getSampleStyleSheet
        from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

        buf = BytesIO()
        doc = SimpleDocTemplate(buf, pagesize=A4)
        styles = getSampleStyleSheet()
        elements = [Paragraph(title, styles["Title"]), Spacer(1, 12)]
        table = Table([headers] + [list(r) for r in rows])
        table.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#002F48")),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                    ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
                ]
            )
        )
        elements.append(table)
        doc.build(elements)
        return buf.getvalue()
