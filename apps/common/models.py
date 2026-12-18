"""Ground-truth business configuration for the club (one singleton row).

Every value the app or the backend used to hard-code (booking durations, slot
length, player range, image limits, password policy, age policy, currency,
consent version, sales-alert roles) lives here and is edited from
Admin > Ajustes. The mobile app reads it through the API; the backend reads it
through ``apps.common.services.site_config()`` / ``SiteConfig.load()``.

The singleton is the row with ``pk=1``: ``load()`` creates it on first use, so
consumers never have to handle "not configured yet" — the field defaults are
the operator-approved values.
"""

from django.db import DatabaseError, models


class SiteConfig(models.Model):
    """Singleton (pk=1) with the club's configurable business parameters."""

    # Booking flow (C8/C11, I1–I3): durations in minutes, slot granularity and
    # how many people fit in one reservation.
    booking_durations = models.CharField(
        max_length=64,
        default="60,90,120",
        help_text="Duraciones de reserva en minutos, separadas por comas",
    )
    slot_minutes = models.PositiveSmallIntegerField(default=30)
    players_min = models.PositiveSmallIntegerField(default=1)
    players_max = models.PositiveSmallIntegerField(default=8)

    # Upload policy (I4): proof images from the app.
    image_max_bytes = models.PositiveIntegerField(default=5242880)
    image_max_px = models.PositiveIntegerField(default=1920)
    image_quality = models.PositiveSmallIntegerField(default=85)

    # Account policy (I5, I7, I11).
    password_min_length = models.PositiveSmallIntegerField(default=8)
    min_age = models.PositiveSmallIntegerField(default=18)
    consent_version = models.CharField(max_length=16, default="1.0")

    # Presentation (I10).
    currency_symbol = models.CharField(max_length=4, default="$")

    # App contract ``config.time_groups``: hour boundaries (0-23) the app uses
    # to group the booking grid into manana/tarde/noche. Exposed through
    # ``GET /api/club/``; the app refuses to start without them (fail loud).
    morning_until_hour = models.PositiveSmallIntegerField(
        default=12,
        help_text="Hora (0-23) hasta la que la app agrupa como 'manana'",
    )
    afternoon_until_hour = models.PositiveSmallIntegerField(
        default=18,
        help_text="Hora (0-23) hasta la que la app agrupa como 'tarde'",
    )

    # F9: which staff roles get the sales-alert email on every confirmed
    # reservation/payment. superadmin + dueno on by default (decided 2026-12-15).
    notify_sales_superadmin = models.BooleanField(default=True)
    notify_sales_dueno = models.BooleanField(default=True)
    notify_sales_gerente = models.BooleanField(default=False)
    notify_sales_recepcionista = models.BooleanField(default=False)

    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "configuracion del sitio"
        verbose_name_plural = "configuracion del sitio"

    def __str__(self):
        return "SiteConfig"

    @classmethod
    def load(cls) -> "SiteConfig":
        """The singleton row, created with defaults on first use.

        The field defaults are the Admin config's initial values. If the table
        is missing or the database is unreachable this raises loudly — it never
        falls back to ad-hoc configuration dicts (operator rule: NO SILENT
        FALLBACKS).
        """
        try:
            config, _created = cls.objects.get_or_create(pk=1)
        except DatabaseError as err:
            raise RuntimeError(
                "SiteConfig is unreadable (table missing or database unreachable). "
                "Run 'manage.py migrate' before serving requests."
            ) from err
        return config

    @property
    def booking_durations_list(self) -> list[int]:
        """``booking_durations`` parsed into ints, defensively.

        A hand-edited "60, 90,abc,120" must degrade to the numbers it does
        contain instead of crashing a booking request.
        """
        values = []
        for part in (self.booking_durations or "").split(","):
            part = part.strip()
            if not part:
                continue
            try:
                minutes = int(part)
            except ValueError:
                continue
            if minutes > 0:
                values.append(minutes)
        return values

    @property
    def sales_alert_roles(self) -> list[str]:
        """Roles whose accounts receive the sales-alert email (F9)."""
        mapping = (
            ("superadmin", self.notify_sales_superadmin),
            ("dueno", self.notify_sales_dueno),
            ("gerente", self.notify_sales_gerente),
            ("recepcionista", self.notify_sales_recepcionista),
        )
        return [role for role, enabled in mapping if enabled]
