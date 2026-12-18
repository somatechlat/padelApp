"""The ``config`` object of ``GET /api/club/`` — admin-driven client settings.

Single source of truth for every number the mobile app used to hardcode (the
"NADA HARDCODEADO EN LA APP" rule): durations, slot length, player range,
image limits, password/age policy, currency symbol, consent version and
languages.

NO SILENT FALLBACKS (operator rule, 2026-12-15): every value comes from the
admin's ``SiteConfig`` row. If that row cannot be read, this raises and the
endpoint answers 500 — a fabricated config is worse than an explicit error.
``languages`` is the one key not owned by SiteConfig: it is the project's real
i18n catalogue (``settings.LANGUAGES``), not a substituted default.
"""

from django.conf import settings

from apps.bookings import config as booking_config
from apps.bookings.config import BookingConfigError


class ClubConfigError(Exception):
    """The SiteConfig row exists but its values cannot serve the contract."""


def _languages():
    codes = [code for code, _label in getattr(settings, "LANGUAGES", ())]
    if not codes:
        raise ClubConfigError(
            "settings.LANGUAGES esta vacio: no se puede publicar config.languages."
        )
    return codes


def club_config():
    """The contract object. Keys and types are stable — additive only.

    Every value is read from ``SiteConfig``; nothing is substituted with a
    code-level default. Unreadable config raises (the endpoint returns 500).
    """
    cfg = booking_config.site_config()  # raises BookingConfigError when unreadable
    players_min = int(cfg.players_min)
    players_max = int(cfg.players_max)
    if players_min < 1 or players_max < players_min:
        raise ClubConfigError(
            f"Rango de jugadores invalido en SiteConfig: min={players_min} max={players_max}."
        )
    morning = int(cfg.morning_until_hour)
    afternoon = int(cfg.afternoon_until_hour)
    if not (0 <= morning <= 23) or not (0 <= afternoon <= 23):
        raise ClubConfigError(
            "time_groups fuera de rango en SiteConfig: "
            f"morning_until={morning} afternoon_until={afternoon} (esperado 0-23)."
        )
    if afternoon <= morning:
        raise ClubConfigError(
            "time_groups invalido en SiteConfig: afternoon_until "
            f"({afternoon}) debe seguir a morning_until ({morning})."
        )
    return {
        "booking_durations": list(booking_config.booking_durations()),
        "slot_minutes": booking_config.slot_minutes(),
        "players": {"min": players_min, "max": players_max},
        "images": {
            "max_bytes": int(cfg.image_max_bytes),
            "max_px": int(cfg.image_max_px),
            "quality": int(cfg.image_quality),
        },
        "auth": {
            "password_min_length": int(cfg.password_min_length),
            "min_age": int(cfg.min_age),
        },
        "pricing": {"currency_symbol": str(cfg.currency_symbol)},
        "consent_version": str(cfg.consent_version),
        "languages": _languages(),
        "time_groups": {
            "morning_until": morning,
            "afternoon_until": afternoon,
        },
    }


__all__ = ["BookingConfigError", "ClubConfigError", "club_config"]
