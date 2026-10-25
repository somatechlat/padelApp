from django.db import transaction
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from apps.events.models import Tournament, TournamentCategory, TournamentRegistration


class CategoryError(ValueError):
    """Category input rejected — a client error (400), not a conflict (409)."""


class TournamentService:
    @staticmethod
    def register(user, tournament, payment_reference=None, partner_name="", category=None):
        if tournament.status != Tournament.Status.OPEN:
            raise ValueError(_("El torneo no acepta inscripciones"))
        if timezone.now() > tournament.registration_deadline:
            tournament.close_if_deadline_passed()
            raise ValueError(_("Inscripciones cerradas"))
        # Business rule: the player picks a category once the admin has created
        # any. With zero active categories the field stays optional so the app
        # keeps working before anyone configures the list.
        if category is not None and not category.is_active:
            raise CategoryError(_("La categoria elegida no esta disponible"))
        if category is None and TournamentCategory.objects.filter(is_active=True).exists():
            raise CategoryError(_("Debes elegir una categoria para inscribirte"))
        with transaction.atomic():
            locked = Tournament.objects.select_for_update().get(pk=tournament.pk)
            existing = TournamentRegistration.objects.filter(tournament=locked, user=user).exists()
            if existing:
                raise ValueError(_("Ya estas inscrito en este torneo"))
            used = TournamentRegistration.objects.filter(
                tournament=locked,
                status__in=(
                    TournamentRegistration.Status.PENDING_PAYMENT,
                    TournamentRegistration.Status.CONFIRMED,
                ),
            ).count()
            if used >= locked.capacity:
                raise ValueError(_("Torneo lleno"))
            reg = TournamentRegistration.objects.create(
                tournament=locked, user=user, partner_name=partner_name, category=category
            )
        from apps.security.services import log_event

        log_event(user, "tournament.register", "TournamentRegistration", reg.id)
        from apps.notifications.tasks import notify_task

        notify_task.delay(
            user.id,
            "tournament_registered",
            "",
            "",
            {
                "tournament": tournament.name_localized,
                "tournament_id": tournament.id,
            },
        )
        return reg

    @staticmethod
    def confirm(registration):
        registration.status = TournamentRegistration.Status.CONFIRMED
        registration.save(update_fields=["status"])
        from apps.notifications.services import NotificationService

        NotificationService.notify(
            registration.user,
            "tournament_confirmed",
            data={
                "tournament": registration.tournament.name_localized,
                "tournament_id": registration.tournament_id,
            },
        )
        return registration
