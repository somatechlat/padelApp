import logging
from datetime import timedelta

from celery import shared_task
from django.utils import timezone

from apps.events.models import NewsPost, Tournament, TournamentRegistration
from apps.notifications.services import NotificationService

logger = logging.getLogger(__name__)


@shared_task(bind=True, max_retries=3, default_retry_delay=5)
def tournament_reminder_task(self):
    """Notify confirmed participants one day before the tournament starts."""
    start = timezone.now() + timedelta(days=1)
    start_day = start.date()
    tournaments = Tournament.objects.filter(
        status__in=(Tournament.Status.OPEN, Tournament.Status.IN_PROGRESS),
        start_date=start_day,
    )
    sent = 0
    for tournament in tournaments:
        regs = tournament.registrations.filter(
            status=TournamentRegistration.Status.CONFIRMED
        ).select_related("user")
        for reg in regs:
            try:
                NotificationService.notify(
                    reg.user,
                    "tournament_reminder",
                    data={
                        "tournament": tournament.name_localized,
                        "tournament_id": tournament.id,
                    },
                )
                sent += 1
            except Exception:
                logger.exception(
                    "Failed to send tournament reminder to user %s for tournament %s",
                    reg.user_id,
                    tournament.id,
                )
    return sent


@shared_task(bind=True, max_retries=3, default_retry_delay=5)
def publish_due_news(self):
    """Aviso de noticias programadas cuya hora de publicacion llego (B11).

    La visibilidad es automatica (`published_at <= now`); esta tarea solo
    envia el aviso a los usuarios una vez por noticia. Necesita una entrada en
    `CELERY_BEAT_SCHEDULE`.
    """
    from apps.events.services import NewsService

    due = NewsPost.objects.filter(
        status=NewsPost.Status.PUBLISHED,
        published_at__lte=timezone.now(),
        announced_at__isnull=True,
    )
    sent = 0
    for news in due:
        try:
            NewsService.announce(news)
            sent += 1
        except Exception:
            logger.exception("Failed to announce news %s", news.id)
    return sent
