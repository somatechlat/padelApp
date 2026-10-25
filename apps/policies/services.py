from dataclasses import dataclass
from decimal import Decimal

from django.utils import timezone
from django.utils.translation import gettext, gettext_noop

from apps.bookings.models import Booking
from apps.policies.models import CancellationPolicy

# Cancellation terms shown in the booking-confirmation emails. The literals
# are wrapped at definition time (gettext on a variable is not extractable)
# and translated at render time, so they land in the catalogs for every
# locale. Values come from the live CancellationPolicy row, never hard-coded.
CLAUSE_HEADING = gettext_noop("Condiciones de cancelación")
CLAUSE_TEMPLATES = (
    gettext_noop("Cancelación gratuita hasta {hours} horas antes del inicio de la reserva."),
    gettext_noop(
        "Cancelación con menos de {hours} horas de anticipación: se cobra el "
        "{penalty}% del valor de la reserva."
    ),
    gettext_noop("Inasistencia (no show): se cobra el {no_show}% del valor de la reserva."),
)


@dataclass
class PenaltyResult:
    ratio: Decimal
    amount: Decimal


class PolicyService:
    @staticmethod
    def get_policy(booking):
        return CancellationPolicy.objects.filter(venue=booking.court.venue, active=True).first()

    @staticmethod
    def cancellation_clauses():
        """(heading, [line, ...]) with the club's cancellation terms.

        Localized for the language active on the current thread; callers wrap
        it in ``translation.override(user.language_code)``. Empty when the
        club has no active policy configured.
        """
        policy = CancellationPolicy.objects.filter(active=True).first()
        if policy is None:
            return "", []
        params = {
            "hours": policy.free_window_hours,
            "penalty": int(policy.penalty_ratio * 100),
            "no_show": int(policy.no_show_ratio * 100),
        }
        lines = [gettext(template).format(**params) for template in CLAUSE_TEMPLATES]
        return gettext(CLAUSE_HEADING), lines

    @staticmethod
    def evaluate(booking, now=None):
        now = now or timezone.now()
        policy = PolicyService.get_policy(booking)
        if policy is None:
            return PenaltyResult(Decimal("0"), Decimal("0"))
        if now > booking.start_at:
            ratio = policy.no_show_ratio
        elif (booking.start_at - now).total_seconds() / 3600 >= policy.free_window_hours:
            ratio = Decimal("0")
        else:
            ratio = policy.penalty_ratio
        amount = (booking.price * ratio).quantize(Decimal("0.01"))
        return PenaltyResult(ratio=ratio, amount=amount)

    @staticmethod
    def mark_no_show(booking):
        # Server time is authoritative (SRS: never trust the client clock).
        booking.transition_to(Booking.Status.NO_SHOW)
        return booking
