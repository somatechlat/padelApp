from django.conf import settings
from django.db import models
from django.utils import timezone


class TimeSlot(models.Model):
    class Status(models.TextChoices):
        AVAILABLE = "available", "Disponible"
        BOOKED = "booked", "Reservado"
        HELD = "held", "En espera"
        BLOCKED = "blocked", "Bloqueado"

    court = models.ForeignKey("courts.Court", on_delete=models.CASCADE, related_name="slots")
    date = models.DateField()
    start = models.TimeField()
    end = models.TimeField()
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.AVAILABLE)
    # Why the slot is blocked ("Academia", "Mantenimiento interno", …) and, for
    # recurring blocks, the rule that materialized it. One-off blocks keep
    # block_rule empty and are freed slot by slot, exactly as before.
    block_reason = models.CharField(max_length=80, blank=True, default="")
    block_rule = models.ForeignKey(
        "scheduling.SlotBlockRule",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="slots",
    )

    class Meta:
        verbose_name = "franja"
        verbose_name_plural = "franjas"
        ordering = ("date", "start")
        constraints = [
            models.UniqueConstraint(
                fields=("court", "date", "start"), name="uniq_court_date_start"
            ),
            models.CheckConstraint(
                condition=models.Q(end__gt=models.F("start")),
                name="chk_slot_time_order",
            ),
        ]
        indexes = [
            models.Index(fields=["court", "date", "status"], name="idx_slot_court_date_status"),
        ]

    def __str__(self):
        return f"{self.court} {self.date} {self.start}-{self.end}"

    @property
    def block_label(self):
        """What the calendar shows for a blocked slot: the chosen reason."""
        return self.block_reason or self.get_status_display()


class SlotBlockRule(models.Model):
    """Recurring weekly block: the "Academia" system (C2–C4).

    Days of the week + a time range + an optional end date. It materializes as
    ``TimeSlot`` rows with ``status=blocked`` (one per 30-min slot in the
    range) — never by moving or deleting a booking. Slots already booked or
    held when the rule lands are left untouched: the block shows up beside the
    reservation and the operator resolves it.
    """

    court = models.ForeignKey("courts.Court", on_delete=models.CASCADE, related_name="block_rules")
    reason = models.CharField(max_length=80, default="Academia", verbose_name="motivo")
    # 0=Lunes .. 6=Domingo, same numbering as CourtSchedule.weekday.
    weekdays = models.JSONField(default=list, verbose_name="dias de la semana")
    start_time = models.TimeField(verbose_name="hora de inicio")
    end_time = models.TimeField(verbose_name="hora de fin")
    start_date = models.DateField(default=timezone.localdate, verbose_name="desde")
    end_date = models.DateField(null=True, blank=True, verbose_name="hasta")
    active = models.BooleanField(default=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="block_rules",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "regla de bloqueo"
        verbose_name_plural = "reglas de bloqueo"
        ordering = ("-created_at",)
        constraints = [
            models.CheckConstraint(
                condition=models.Q(end_time__gt=models.F("start_time")),
                name="chk_blockrule_time_order",
            ),
        ]

    def __str__(self):
        return f"{self.reason} · {self.court} {self.start_time:%H:%M}-{self.end_time:%H:%M}"

    def clean(self):
        from django.core.exceptions import ValidationError

        days = self.weekdays or []
        if not days:
            raise ValidationError({"weekdays": "Seleccione al menos un dia de la semana."})
        if any(not isinstance(d, int) or d < 0 or d > 6 for d in days):
            raise ValidationError({"weekdays": "Dias de la semana invalidos."})
        if self.start_time and self.end_time and self.start_time >= self.end_time:
            raise ValidationError({"end_time": "La hora de fin debe ser posterior a la de inicio."})

    @property
    def weekdays_display(self):
        names = ("Lun", "Mar", "Mie", "Jue", "Vie", "Sab", "Dom")
        return ", ".join(names[d] for d in sorted(self.weekdays or []) if 0 <= d <= 6)

    def covers(self, day):
        """True when the rule fires on ``day`` (weekday + date window)."""
        if not self.active:
            return False
        if day.weekday() not in (self.weekdays or []):
            return False
        if day < self.start_date:
            return False
        return self.end_date is None or day <= self.end_date


class MaintenanceWindow(models.Model):
    court = models.ForeignKey(
        "courts.Court", on_delete=models.CASCADE, related_name="maintenance_windows"
    )
    start = models.DateTimeField()
    end = models.DateTimeField()
    reason = models.CharField(max_length=200, blank=True)

    class Meta:
        verbose_name = "mantenimiento"
        verbose_name_plural = "mantenimientos"
        constraints = [
            models.CheckConstraint(
                condition=models.Q(end__gt=models.F("start")),
                name="chk_maintenance_time_order",
            ),
        ]

    def __str__(self):
        return f"{self.court} {self.start} - {self.end}"


class BookingHold(models.Model):
    court = models.ForeignKey("courts.Court", on_delete=models.CASCADE)
    slot = models.ForeignKey(TimeSlot, on_delete=models.CASCADE, related_name="holds")
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="holds"
    )
    expires_at = models.DateTimeField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "reserva temporal"
        verbose_name_plural = "reservas temporales"

    @property
    def is_expired(self):
        return timezone.now() > self.expires_at

    def __str__(self):
        return f"{self.user} -> {self.slot}"
