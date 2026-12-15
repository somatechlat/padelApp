"""Booking configuration read from the admin (single source of truth).

C11: the reservation durations must NOT be hardcoded in the app, the API or
the admin modal — they come from the admin's ``SiteConfig`` (Ajustes) and are
exposed to clients through ``GET /api/club/`` (``config.booking_durations``).

NO SILENT FALLBACKS (operator rule, 2026-12-15): every value comes from
``SiteConfig``. If the config row cannot be read, or a needed setting is
missing or invalid, these helpers raise ``BookingConfigError`` at call time
instead of inventing a default. A booking is never priced or offered on
numbers the admin did not configure.
"""


class BookingConfigError(Exception):
    """The admin configuration is missing, unreadable or invalid. Fail loud."""


def site_config():
    """The SiteConfig singleton. Raises ``BookingConfigError`` when unusable.

    ``apps.common.models.SiteConfig`` is owned by another module; if it is
    absent or its table cannot be read, callers get an explicit error — never
    a fabricated configuration.
    """
    try:
        from apps.common.models import SiteConfig
    except ImportError as err:
        raise BookingConfigError(
            "SiteConfig no existe en apps.common.models: la configuracion del "
            "sitio es obligatoria para operar reservas."
        ) from err
    try:
        return SiteConfig.load()
    except Exception as err:
        raise BookingConfigError(
            f"No se pudo leer la configuracion del sitio (SiteConfig): {err}"
        ) from err


def booking_durations():
    """Reservation durations in minutes, exactly as the admin configured them.

    Raises ``BookingConfigError`` when the config has no valid duration: a
    booking cannot be offered at durations nobody configured.
    """
    cfg = site_config()
    values = sorted({int(v) for v in cfg.booking_durations_list})
    if not values:
        raise BookingConfigError(
            "SiteConfig.booking_durations no tiene duraciones validas: "
            "configure las duraciones de reserva en Admin > Ajustes."
        )
    return tuple(values)


def slot_minutes():
    """Length of a bookable slot in minutes, exactly as the admin configured it."""
    cfg = site_config()
    try:
        value = int(cfg.slot_minutes)
    except (TypeError, ValueError) as err:
        raise BookingConfigError(
            f"SiteConfig.slot_minutes no es valido: {cfg.slot_minutes!r}"
        ) from err
    if value <= 0:
        raise BookingConfigError(
            f"SiteConfig.slot_minutes debe ser mayor que 0 (configurado: {value})."
        )
    return value
