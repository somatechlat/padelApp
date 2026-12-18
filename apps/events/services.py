"""Business logic for events, tournaments, news, change requests and the feed.

Serializers validate and reshape; views translate errors to HTTP. Everything
that decides *what happens* lives here (AGENTS.md §3).
"""

import logging
from datetime import timedelta

from django.db import transaction
from django.db.models import Q
from django.utils import timezone
from django.utils.translation import gettext_lazy as _
from django.utils.translation import override as translation_override

from apps.events.models import (
    Category,
    ChangeRequest,
    Event,
    EventRegistration,
    NewsPost,
    Tournament,
    TournamentRegistration,
)

# B6: un item agotado se retira del slider 48h despues de agotarse.
SOLD_OUT_HIDE_HOURS = 48

# B11: imagen de noticia — 1200x630 px, JPG/PNG, maximo 5 MB.
NEWS_IMAGE_SIZE = (1200, 630)
NEWS_IMAGE_MAX_BYTES = 5 * 1024 * 1024
NEWS_IMAGE_FORMATS = ("JPEG", "PNG")

logger = logging.getLogger(__name__)


class CategoryError(ValueError):
    """Category input rejected — a client error (400), not a conflict (409)."""


class NotOpenError(ValueError):
    """The event/tournament does not accept registrations right now (400)."""


class FullError(ValueError):
    """No spots left (409)."""


class LevelMismatchError(Exception):
    """A4: el nivel/categoria del jugador no cumple el requisito del evento.

    Nunca auto-upgrade — el error orienta al usuario a solicitar el cambio (A3).
    """

    code = "level_mismatch"
    default_message = _(
        "No puedes inscribirte en este torneo/liga/queda. Si crees que esto es "
        "un error, puedes pedir una modificación de tu nivel y demás en la "
        "parte administrativa"
    )

    def __init__(self, message=None):
        super().__init__(message or self.default_message)


def validate_player_eligibility(user, categories, required_skill_level):
    """A4 — COINCIDENCIA ESTRICTA del nivel del jugador.

    El admin decide que eventos exigen nivel (``required_skill_level``); un
    evento sin nivel exigido no bloquea. Cuando el evento exige nivel, el nivel
    del jugador debe **coincidir exactamente** con el exigido: se NIEGA la
    inscripcion si es mas bajo (nivel 2 en evento de nivel 4) y tambien si es
    mas alto (nivel 4 en evento de nivel 2). La categoria del jugador debe
    estar entre las categorias del evento.
    """
    category_ids = {category.id for category in categories}
    if category_ids and user.category_id not in category_ids:
        raise LevelMismatchError()
    if required_skill_level is not None:
        player_level = user.skill_level
        if player_level is None or player_level.order != required_skill_level.order:
            raise LevelMismatchError()


def _validate_category_choice(category, event_categories):
    """B2: si el evento tiene categorias, elegir una es obligatorio."""
    if event_categories:
        if category is None:
            raise CategoryError(_("Debes elegir una categoria para inscribirte"))
        allowed = {c.id for c in event_categories}
        if not category.is_active or category.id not in allowed:
            raise CategoryError(_("La categoria elegida no esta disponible"))
    elif category is not None and not category.is_active:
        raise CategoryError(_("La categoria elegida no esta disponible"))


def _mark_sold_out(obj, is_full):
    """B6: stamp/clear `sold_out_since` when an item fills up or frees a spot."""
    if is_full and obj.sold_out_since is None:
        obj.sold_out_since = timezone.now()
        obj.save(update_fields=["sold_out_since"])
    elif not is_full and obj.sold_out_since is not None:
        obj.sold_out_since = None
        obj.save(update_fields=["sold_out_since"])


class EventService:
    @staticmethod
    def register(user, event, category=None):
        """'Me apunto' — RSVP con la validacion de A4/B2."""
        if not event.allow_registration:
            raise NotOpenError(_("Este evento no acepta inscripciones"))
        if event.status != Event.Status.PUBLISHED:
            raise NotOpenError(_("El evento no esta publicado"))
        if event.is_full:
            raise FullError(_("El evento esta completo"))
        event_categories = list(event.categories.all())
        _validate_category_choice(category, event_categories)
        # A4: el CAMPO del admin decide — si el evento exige nivel/categoria
        # (torneo, liga O quedada), el jugador debe coincidir exactamente.
        if event_categories or event.required_skill_level is not None:
            validate_player_eligibility(
                user, event_categories, event.required_skill_level
            )
        with transaction.atomic():
            reg, created = EventRegistration.objects.get_or_create(
                event=event,
                user=user,
                defaults={
                    "status": EventRegistration.Status.GOING,
                    "category": category,
                },
            )
            if not created and reg.status != EventRegistration.Status.GOING:
                reg.status = EventRegistration.Status.GOING
                reg.category = category
                reg.save(update_fields=["status", "category"])
        _mark_sold_out(event, event.is_full)
        if created:
            from apps.notifications.tasks import notify_task

            notify_task.delay(
                user.id,
                "event_registered",
                "",
                "",
                {"title": event.title_localized, "event_id": event.id},
            )
        return reg

    @staticmethod
    def leave(user, event):
        EventRegistration.objects.filter(event=event, user=user).update(
            status=EventRegistration.Status.CANCELLED
        )
        _mark_sold_out(event, event.is_full)
        return event

    @staticmethod
    def notify_published(event):
        """Aviso de evento publicado a todos los usuarios activos."""
        from django.contrib.auth import get_user_model

        from apps.notifications.tasks import notify_task

        for uid in (
            get_user_model()
            .objects.filter(status="active", is_active=True)
            .values_list("id", flat=True)
        ):
            notify_task.delay(
                uid,
                "event_published",
                "",
                "",
                {"title": event.title_localized, "event_id": event.id},
            )


class TournamentService:
    @staticmethod
    def register(user, tournament, payment_reference=None, partner_name="", category=None):
        if tournament.status != Tournament.Status.OPEN:
            raise ValueError(_("El torneo no acepta inscripciones"))
        if timezone.now() > tournament.registration_deadline:
            tournament.close_if_deadline_passed()
            raise ValueError(_("Inscripciones cerradas"))
        # B1b/B2: con categorias seleccionadas en el torneo, elegir una es
        # obligatorio y debe ser de las del torneo. Sin categorias se conserva
        # la regla historica: obligatorio mientras exista una categoria activa.
        event_categories = list(tournament.categories.all())
        if event_categories:
            _validate_category_choice(category, event_categories)
        else:
            if category is not None and not category.is_active:
                raise CategoryError(_("La categoria elegida no esta disponible"))
            if category is None and Category.objects.filter(is_active=True).exists():
                raise CategoryError(_("Debes elegir una categoria para inscribirte"))
        # A4: los torneos siempre validan nivel/categoria del jugador.
        validate_player_eligibility(user, event_categories, tournament.required_skill_level)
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
        _mark_sold_out(tournament, tournament.sold_out)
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


class OpenMatchService:
    @staticmethod
    def notify_category(match):
        """Push + in-app a todos los jugadores del mismo nivel."""
        from apps.notifications.tasks import notify_task
        from apps.users.models import User

        title = "Nuevo partido en tu categoría"
        body = (
            f"{match.created_by.full_name or match.created_by.email} "
            f"armó un partido el {match.date} a las {match.start_time.strftime('%H:%M')}."
        )
        targets = User.objects.filter(
            skill_level_id=match.skill_level_id,
            status="active",
            is_active=True,
        ).exclude(id=match.created_by_id)
        for user in targets.iterator():
            notify_task.delay(
                user.id,
                "open_match_created",
                title,
                body,
                {"match_id": match.id, "skill_level": match.skill_level},
            )


class NewsService:
    @staticmethod
    def validate_image(image):
        """B11 — la imagen es obligatoria: 1200x630 px, JPG/PNG, max. 5 MB.

        Lanza ``ValueError`` con el mensaje listo para mostrar.
        """
        if image is None:
            raise ValueError(_("La imagen es obligatoria"))
        size = getattr(image, "size", None)
        if size is not None and size > NEWS_IMAGE_MAX_BYTES:
            raise ValueError(_("La imagen supera el maximo de 5 MB"))
        fmt = width = height = None
        try:
            from PIL import Image

            image.seek(0)
            with Image.open(image) as img:
                fmt = img.format
                width, height = img.size
                img.verify()
        except Exception as exc:
            raise ValueError(_("La imagen no es un archivo de imagen valido")) from exc
        finally:
            try:
                image.seek(0)
            except Exception:
                pass
        if fmt not in NEWS_IMAGE_FORMATS:
            raise ValueError(_("La imagen debe ser JPG o PNG"))
        if (width, height) != NEWS_IMAGE_SIZE:
            raise ValueError(
                _("La imagen debe medir 1200x630 px (mide %(w)sx%(h)s px)")
                % {"w": width, "h": height}
            )

    @staticmethod
    def publish(news, announce=True):
        """Publica la noticia AHORA (B11) y, si corresponde, avisa a los users."""
        news.status = NewsPost.Status.PUBLISHED
        news.published_at = timezone.now()
        news.save(update_fields=["status", "published_at"])
        if announce:
            NewsService.announce(news)
        return news

    @staticmethod
    def schedule(news, published_at, announce=False):
        """Deja la noticia publicada con hora controlada (puede ser futura)."""
        news.status = NewsPost.Status.PUBLISHED
        news.published_at = published_at
        news.announced_at = None
        news.save(update_fields=["status", "published_at", "announced_at"])
        if announce and published_at <= timezone.now():
            NewsService.announce(news)
        return news

    @staticmethod
    def announce(news):
        """Aviso de noticia publicada a todos los usuarios activos."""
        from django.contrib.auth import get_user_model

        from apps.notifications.tasks import notify_task

        for user in get_user_model().objects.filter(status="active").iterator():
            notify_task.delay(
                user.id,
                "news_published",
                news.title_localized,
                news.body_localized[:200],
                {"news_id": news.id},
            )
        news.announced_at = timezone.now()
        news.save(update_fields=["announced_at"])


class ChangeRequestService:
    """A3 — solicitudes de cambio de nivel/categoria. Solo el admin decide."""

    @staticmethod
    def submit(user, reason, requested_skill_level=None, requested_category=None):
        if not requested_skill_level and not requested_category:
            raise ValueError(_("Debes solicitar un cambio de nivel o de categoria"))
        return ChangeRequest.objects.create(
            user=user,
            requested_skill_level=requested_skill_level,
            requested_category=requested_category,
            reason=reason,
        )

    @staticmethod
    def approve(change_request, handled_by):
        if change_request.status != ChangeRequest.Status.PENDING:
            raise ValueError(_("La solicitud ya fue atendida"))
        user = change_request.user
        changed = []
        with transaction.atomic():
            if change_request.requested_skill_level_id:
                user.skill_level = change_request.requested_skill_level
                changed.append("skill_level")
            if change_request.requested_category_id:
                user.category = change_request.requested_category
                changed.append("category")
            if changed:
                user.save(update_fields=changed)
            change_request.status = ChangeRequest.Status.APPROVED
            change_request.handled_by = handled_by
            change_request.handled_at = timezone.now()
            change_request.save(update_fields=["status", "handled_by", "handled_at"])
        from apps.security.services import log_event

        log_event(handled_by, "change_request.approve", "ChangeRequest", change_request.id)
        _notify_change_request(change_request, approved=True)
        return change_request

    @staticmethod
    def reject(change_request, handled_by):
        if change_request.status != ChangeRequest.Status.PENDING:
            raise ValueError(_("La solicitud ya fue atendida"))
        change_request.status = ChangeRequest.Status.REJECTED
        change_request.handled_by = handled_by
        change_request.handled_at = timezone.now()
        change_request.save(update_fields=["status", "handled_by", "handled_at"])
        from apps.security.services import log_event

        log_event(handled_by, "change_request.reject", "ChangeRequest", change_request.id)
        _notify_change_request(change_request, approved=False)
        return change_request


def _notify_change_request(change_request, approved):
    """Notifica al usuario la resolucion (mismo patron que otros call sites)."""
    from apps.notifications.tasks import notify_task

    lang = getattr(change_request.user, "language_code", None) or "es"
    with translation_override(lang):
        if approved:
            title = str(_("Solicitud de cambio aprobada"))
            body = str(_("Tu nivel/categoría fue actualizado por el administrador."))
        else:
            title = str(_("Solicitud de cambio rechazada"))
            body = str(
                _("El administrador rechazó tu solicitud de cambio de nivel/categoría.")
            )
    event_type = "change_request_approved" if approved else "change_request_rejected"
    notify_task.delay(
        change_request.user_id,
        event_type,
        title,
        body,
        {"change_request_id": change_request.id},
    )


class FeedService:
    """El slider unico del home (B3): una sola lista mezclada y publica."""

    @staticmethod
    def slider_items(request=None):
        now = timezone.now()
        stale_before = now - timedelta(hours=SOLD_OUT_HIDE_HOURS)
        items = []
        items += FeedService._event_items(stale_before, request)
        items += FeedService._tournament_items(stale_before, request)
        items += FeedService._news_items(now, request)
        items.sort(key=lambda item: (item["date"], item["start_time"]))
        return items

    @staticmethod
    def _image_url(obj, request):
        image = getattr(obj, "image", None)
        if not image:
            return ""
        url = image.url
        if request is not None:
            return request.build_absolute_uri(url)
        return url

    @staticmethod
    def _event_items(stale_before, request):
        items = []
        qs = (
            Event.published.filter(in_slider=True)
            .exclude(sold_out_since__lte=stale_before)
            .prefetch_related("categories")
        )
        for event in qs:
            # Contrato del feed: 'date'/'start_time' salen de start_at. Sin
            # datos reales el item se omite y se registra — no se inventa.
            if event.start_at is None or not event.title_localized:
                logger.warning(
                    "feed: skipping event %s — missing start_at/title (required fields)",
                    event.pk,
                )
                continue
            start = timezone.localtime(event.start_at)
            end = timezone.localtime(event.end_at) if event.end_at else None
            kind = "league" if event.event_type == Event.Category.LIGA else "event"
            items.append(
                {
                    "kind": kind,
                    "id": event.id,
                    "title": event.title_localized,
                    "summary": event.description_localized[:200],
                    "image": FeedService._image_url(event, request),
                    "date": start.strftime("%Y-%m-%d"),
                    "start_time": start.strftime("%H:%M"),
                    "end_time": end.strftime("%H:%M") if end else "",
                    "spots_left": event.spots_left,
                    "capacity": event.capacity,
                    "sold_out": event.sold_out,
                    "detail_type": kind,
                    "detail_id": event.id,
                }
            )
        return items

    @staticmethod
    def _tournament_items(stale_before, request):
        items = []
        qs = (
            Tournament.objects.exclude(status=Tournament.Status.DRAFT)
            .filter(in_slider=True)
            .exclude(sold_out_since__lte=stale_before)
        )
        for tournament in qs:
            if not tournament.name_localized:
                logger.warning(
                    "feed: skipping tournament %s — missing name (required field)",
                    tournament.pk,
                )
                continue
            items.append(
                {
                    "kind": "tournament",
                    "id": tournament.id,
                    "title": tournament.name_localized,
                    "summary": tournament.description_localized[:200],
                    "image": FeedService._image_url(tournament, request),
                    "date": tournament.start_date.strftime("%Y-%m-%d"),
                    "start_time": "",
                    "end_time": "",
                    "spots_left": tournament.spots_left,
                    "capacity": tournament.capacity,
                    "sold_out": tournament.sold_out,
                    "detail_type": "tournament",
                    "detail_id": tournament.id,
                }
            )
        return items

    @staticmethod
    def _news_items(now, request):
        items = []
        qs = NewsPost.objects.filter(
            status=NewsPost.Status.PUBLISHED,
            in_slider=True,
        ).filter(Q(published_at__isnull=True) | Q(published_at__lte=now))
        for news in qs:
            published = timezone.localtime(news.published_at) if news.published_at else None
            # 'date' sale de published_at y el resumen es SU campo — sin
            # prestamo de otros campos ni valores inventados.
            if published is None or not news.title_localized:
                logger.warning(
                    "feed: skipping news %s — missing published_at/title (required fields)",
                    news.pk,
                )
                continue
            items.append(
                {
                    "kind": "news",
                    "id": news.id,
                    "title": news.title_localized,
                    "summary": news.summary[:200],
                    "image": FeedService._image_url(news, request),
                    "date": published.strftime("%Y-%m-%d"),
                    "start_time": published.strftime("%H:%M"),
                    "end_time": "",
                    "spots_left": None,
                    "capacity": 0,
                    "sold_out": False,
                    "detail_type": "news",
                    "detail_id": news.id,
                }
            )
        return items
