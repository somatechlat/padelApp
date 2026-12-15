from datetime import date as date_type
from datetime import datetime, timedelta
from decimal import Decimal

from django.contrib import messages
from django.shortcuts import get_object_or_404, redirect
from django.utils import timezone
from django.views.generic import TemplateView

from apps.adminpanel.mixins import StaffRequiredMixin
from apps.events.models import (
    Category,
    Event,
    EventRegistration,
    NewsPost,
    Tournament,
    TournamentRegistration,
)
from apps.events.services import EventService, NewsService
from apps.security.services import log_event
from apps.users.models import SkillLevel


def _parse_dt(value):
    """'2026-12-15T10:00' -> aware datetime in the club timezone."""
    dt = datetime.fromisoformat(value)
    if timezone.is_naive(dt):
        dt = timezone.make_aware(dt)
    return dt


def _ids_from_post(request, field):
    """Multi-select values -> ints (ignoring junk)."""
    ids = []
    for raw in request.POST.getlist(field):
        try:
            ids.append(int(raw))
        except (TypeError, ValueError):
            continue
    return ids


class EventsAdminView(StaffRequiredMixin, TemplateView):
    template_name = "adminpanel/events.html"

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["tournaments"] = Tournament.objects.prefetch_related("categories").order_by(
            "-start_date"
        )
        ctx["events"] = (
            Event.objects.prefetch_related("registrations", "categories")
            .select_related("required_skill_level")
            .order_by("-start_at")
        )
        ctx["event_registrations"] = (
            EventRegistration.objects.select_related("event", "user", "category")
            .filter(status=EventRegistration.Status.GOING)
            .order_by("-created_at")[:50]
        )
        ctx["news"] = NewsPost.objects.all().order_by("-published_at")
        # Catalogo COMPARTIDO de categorias (A1): torneos y ligas.
        ctx["categories"] = Category.objects.all()
        ctx["skill_levels"] = SkillLevel.objects.filter(is_active=True)
        ctx["registrations"] = TournamentRegistration.objects.select_related(
            "tournament", "user", "category"
        ).order_by("-created_at")[:50]
        # Valores del selector de tipo de evento (sigue siendo el campo
        # `category` del POST; internamente es `event_type`).
        ctx["event_types"] = Event.Category.choices
        return ctx

    def post(self, request, *args, **kwargs):
        action = request.POST.get("action") or ""
        handler = getattr(self, f"_action_{action}", None)
        if handler is None:
            messages.error(request, "Accion no valida.")
        else:
            handler(request)
        return redirect("adminpanel:events")

    # --- Eventos -----------------------------------------------------------

    def _action_create_event(self, request):
        title = request.POST.get("title", "").strip()
        description = request.POST.get("description", "")
        location = request.POST.get("location", "")
        category = request.POST.get("category", "quedada")
        start_at = request.POST.get("start_at", "")
        end_at = request.POST.get("end_at", "")
        if not title:
            messages.error(request, "El titulo es obligatorio.")
            return
        try:
            start_dt = _parse_dt(start_at)
            end_dt = _parse_dt(end_at)
        except (ValueError, TypeError):
            messages.error(request, "Fecha u hora invalida.")
            return
        try:
            capacity = int(request.POST.get("capacity", 0) or 0)
        except (ValueError, TypeError):
            capacity = 0
        image_file = request.FILES.get("image")
        e = Event.objects.create(
            title=title,
            title_es=title,
            description_es=description,
            location=location,
            event_type=category,
            start_at=start_dt,
            end_at=end_dt,
            status="published",
            capacity=capacity,
            allow_registration=request.POST.get("allow_registration") == "on",
            in_slider=request.POST.get("in_slider") == "on",
            image=image_file if image_file else None,
            required_skill_level=self._skill_level_from_post(request),
            created_by=request.user,
        )
        self._set_event_categories(request, e)
        messages.success(request, f"Evento '{e.title}' creado exitosamente.")
        log_event(request.user, "admin.event_create", "Event", e.id)
        EventService.notify_published(e)

    def _action_edit_event(self, request):
        e = get_object_or_404(Event, id=request.POST.get("event_id"))
        try:
            capacity = int(request.POST.get("capacity", e.capacity) or 0)
        except (ValueError, TypeError):
            messages.error(request, "Capacidad invalida. Use un numero entero.")
            return
        e.title = request.POST.get("title", e.title)
        e.title_es = e.title
        e.description_es = request.POST.get("description", e.description_es)
        e.location = request.POST.get("location", e.location)
        e.event_type = request.POST.get("category", e.event_type)
        e.allow_registration = request.POST.get("allow_registration") == "on"
        e.in_slider = request.POST.get("in_slider") == "on"
        e.capacity = capacity
        start_at = request.POST.get("start_at", "")
        end_at = request.POST.get("end_at", "")
        try:
            if start_at:
                e.start_at = _parse_dt(start_at)
            if end_at:
                e.end_at = _parse_dt(end_at)
        except (ValueError, TypeError):
            messages.error(request, "Fecha u hora invalida.")
            return
        image_file = request.FILES.get("image")
        if image_file:
            if e.image:
                e.image.delete(save=False)
            e.image = image_file
        e.required_skill_level = self._skill_level_from_post(request, e.required_skill_level)
        e.save()
        self._set_event_categories(request, e)
        messages.success(request, f"Evento '{e.title}' actualizado.")
        log_event(request.user, "admin.event_edit", "Event", e.id)

    def _action_delete_event(self, request):
        event_id = request.POST.get("event_id")
        e = get_object_or_404(Event, id=event_id)
        title = e.title
        e.delete()
        messages.success(request, f"Evento '{title}' eliminado.")
        log_event(request.user, "admin.event_delete", "Event", int(event_id))

    def _action_toggle_event(self, request):
        e = get_object_or_404(Event, id=request.POST.get("event_id"))
        e.status = "draft" if e.status == "published" else "published"
        e.save()
        messages.success(request, f"Evento '{e.title}' ahora es {e.get_status_display()}.")
        log_event(request.user, "admin.event_toggle", "Event", e.id)
        if e.status == "published":
            EventService.notify_published(e)

    def _action_toggle_slider_event(self, request):
        """B7/B9: quitar/poner en el slider unico del home."""
        e = get_object_or_404(Event, id=request.POST.get("event_id"))
        e.in_slider = not e.in_slider
        e.save(update_fields=["in_slider"])
        state = "visible en" if e.in_slider else "fuera de"
        messages.success(request, f"Evento '{e.title}' ahora esta {state} el slider.")
        log_event(request.user, "admin.event_slider_toggle", "Event", e.id)

    # --- Torneos -----------------------------------------------------------

    def _action_toggle_tournament(self, request):
        t = get_object_or_404(Tournament, id=request.POST.get("tournament_id"))
        if t.status == "open":
            t.status = "closed"
        elif t.status in ("closed", "draft"):
            t.status = "open"
        t.save()
        messages.success(request, f"Torneo '{t.name}' ahora es {t.get_status_display()}.")
        log_event(request.user, "admin.tournament_toggle", "Tournament", t.id)

    def _action_create_tournament(self, request):
        title = request.POST.get("title", "")
        try:
            capacity = int(request.POST.get("max_teams", 16))
            fee = Decimal(request.POST.get("entry_fee", "0.00"))
            price_pp = Decimal(request.POST.get("price_per_person", "0.00") or "0.00")
        except (ValueError, TypeError, ArithmeticError):
            messages.error(request, "Capacidad o tarifa invalida.")
            return
        start_date = request.POST.get("start_date", "")
        end_date = request.POST.get("end_date", "")
        try:
            sd = date_type.fromisoformat(start_date)
            ed = date_type.fromisoformat(end_date)
        except (ValueError, TypeError):
            messages.error(request, "Fecha de torneo invalida. Use formato YYYY-MM-DD.")
            return
        if ed < sd:
            messages.error(request, "La fecha de fin debe ser igual o posterior a la de inicio.")
            return
        t = Tournament.objects.create(
            name=title,
            name_es=title,
            capacity=capacity,
            price=fee,
            # B12: precio de inscripcion por persona, visible en la app.
            price_per_person=price_pp,
            start_date=sd,
            end_date=ed,
            registration_deadline=timezone.now() + timedelta(days=7),
            status="open",
            in_slider=request.POST.get("in_slider") == "on",
            image=request.FILES.get("image") or None,
            required_skill_level=self._skill_level_from_post(request),
            created_by=request.user,
        )
        self._set_tournament_categories(request, t)
        messages.success(request, f"Torneo '{t.name}' creado exitosamente.")
        log_event(request.user, "admin.tournament_create", "Tournament", t.id)

    def _action_edit_tournament(self, request):
        t = get_object_or_404(Tournament, id=request.POST.get("tournament_id"))
        try:
            capacity = int(request.POST.get("max_teams", t.capacity))
            fee = Decimal(request.POST.get("entry_fee", str(t.price)))
            price_pp = Decimal(
                request.POST.get("price_per_person", str(t.price_per_person)) or "0.00"
            )
        except (ValueError, TypeError, ArithmeticError):
            messages.error(request, "Capacidad o tarifa invalida.")
            return
        t.name = request.POST.get("title", t.name)
        t.name_es = t.name
        t.capacity = capacity
        t.price = fee
        t.price_per_person = price_pp
        t.in_slider = request.POST.get("in_slider") == "on"
        sd = request.POST.get("start_date", "")
        ed = request.POST.get("end_date", "")
        if sd:
            t.start_date = sd
        if ed:
            t.end_date = ed
        image_file = request.FILES.get("image")
        if image_file:
            if t.image:
                t.image.delete(save=False)
            t.image = image_file
        t.required_skill_level = self._skill_level_from_post(request, t.required_skill_level)
        t.save()
        self._set_tournament_categories(request, t)
        messages.success(request, f"Torneo '{t.name}' actualizado.")
        log_event(request.user, "admin.tournament_edit", "Tournament", t.id)

    def _action_delete_tournament(self, request):
        tournament_id = request.POST.get("tournament_id")
        t = get_object_or_404(Tournament, id=tournament_id)
        name = t.name
        t.delete()
        messages.success(request, f"Torneo '{name}' eliminado.")
        log_event(request.user, "admin.tournament_delete", "Tournament", int(tournament_id))

    def _action_toggle_slider_tournament(self, request):
        """B7/B9: quitar/poner en el slider unico del home."""
        t = get_object_or_404(Tournament, id=request.POST.get("tournament_id"))
        t.in_slider = not t.in_slider
        t.save(update_fields=["in_slider"])
        state = "visible en" if t.in_slider else "fuera de"
        messages.success(request, f"Torneo '{t.name}' ahora esta {state} el slider.")
        log_event(request.user, "admin.tournament_slider_toggle", "Tournament", t.id)

    # --- Categorias (catalogo compartido, A1) ------------------------------

    def _action_create_category(self, request):
        name = (request.POST.get("name") or "").strip()
        if not name:
            messages.error(request, "El nombre de la categoria es obligatorio.")
            return
        try:
            order = int(request.POST.get("order", 0) or 0)
        except (ValueError, TypeError):
            messages.error(request, "El orden debe ser un numero entero.")
            return
        if Category.objects.filter(name=name).exists():
            messages.error(request, f"La categoria '{name}' ya existe.")
            return
        c = Category.objects.create(name=name, order=order, is_active=True)
        messages.success(request, f"Categoria '{c.name}' creada.")
        log_event(request.user, "admin.tournament_category_create", "Category", c.id)

    def _action_edit_category(self, request):
        c = get_object_or_404(Category, id=request.POST.get("category_id"))
        name = (request.POST.get("name") or "").strip()
        if not name:
            messages.error(request, "El nombre de la categoria es obligatorio.")
            return
        try:
            order = int(request.POST.get("order", c.order) or 0)
        except (ValueError, TypeError):
            messages.error(request, "El orden debe ser un numero entero.")
            return
        if Category.objects.filter(name=name).exclude(id=c.id).exists():
            messages.error(request, f"La categoria '{name}' ya existe.")
            return
        c.name = name
        c.order = order
        c.is_active = request.POST.get("is_active") == "on"
        c.save()
        messages.success(request, f"Categoria '{c.name}' actualizada.")
        log_event(request.user, "admin.tournament_category_edit", "Category", c.id)

    def _action_toggle_category(self, request):
        c = get_object_or_404(Category, id=request.POST.get("category_id"))
        c.is_active = not c.is_active
        c.save(update_fields=["is_active"])
        state = "activa" if c.is_active else "inactiva"
        messages.success(request, f"Categoria '{c.name}' ahora esta {state}.")
        log_event(request.user, "admin.tournament_category_toggle", "Category", c.id)

    # --- Noticias (B11) ----------------------------------------------------

    def _action_create_news(self, request):
        title = request.POST.get("title", "").strip()
        summary = request.POST.get("summary", "").strip()
        content = request.POST.get("content", "")
        if not title:
            messages.error(request, "El titulo es obligatorio.")
            return
        if not summary:
            messages.error(request, "El resumen es obligatorio.")
            return
        image_file = request.FILES.get("image")
        if not image_file:
            messages.error(request, "La imagen es obligatoria (1200x630 px, JPG/PNG, max. 5 MB).")
            return
        try:
            NewsService.validate_image(image_file)
        except ValueError as exc:
            messages.error(request, str(exc))
            return
        n = NewsPost(
            title=title,
            summary=summary,
            body=content,
            image=image_file,
            link_url=request.POST.get("link_url", ""),
            in_slider=request.POST.get("in_slider") == "on",
            status=NewsPost.Status.DRAFT,
            created_by=request.user,
        )
        n.save()
        # Estado + hora de publicacion (B11): borrador, "publicar ahora" o
        # fecha/hora controlada. Crearla no la publica por si sola.
        status = request.POST.get("status", NewsPost.Status.DRAFT)
        if status != NewsPost.Status.PUBLISHED:
            messages.success(request, f"Noticia '{n.title}' guardada como borrador.")
            log_event(request.user, "admin.news_create", "NewsPost", n.id)
            return
        publish_now = request.POST.get("publish_now") == "on"
        publish_at = request.POST.get("publish_at", "")
        if publish_now or not publish_at:
            NewsService.publish(n)
            messages.success(request, f"Noticia '{n.title}' publicada y notificaciones enviadas.")
        else:
            try:
                NewsService.schedule(n, _parse_dt(publish_at))
            except (ValueError, TypeError):
                messages.error(request, "Fecha u hora de publicacion invalida.")
                return
            messages.success(request, f"Noticia '{n.title}' programada.")
        log_event(request.user, "admin.news_create", "NewsPost", n.id)

    def _action_edit_news(self, request):
        n = get_object_or_404(NewsPost, id=request.POST.get("news_id"))
        n.title = request.POST.get("title", n.title)
        n.summary = request.POST.get("summary", n.summary)
        n.body = request.POST.get("content", n.body)
        n.link_url = request.POST.get("link_url", n.link_url)
        n.in_slider = request.POST.get("in_slider") == "on"
        image_file = request.FILES.get("image")
        if image_file:
            try:
                NewsService.validate_image(image_file)
            except ValueError as exc:
                messages.error(request, str(exc))
                return
            if n.image:
                n.image.delete(save=False)
            n.image = image_file
        # B11: solo se re-publica cuando el admin lo pide explicitamente, para
        # no re-avisar a los usuarios en cada edicion de texto.
        status = request.POST.get("status", n.status)
        publish_now = request.POST.get("publish_now") == "on"
        publish_at = request.POST.get("publish_at", "")
        was_published = n.status == NewsPost.Status.PUBLISHED
        if status == NewsPost.Status.PUBLISHED and (not was_published or publish_now):
            if publish_now or not publish_at:
                NewsService.publish(n)
                messages.success(request, f"Noticia '{n.title}' publicada y notificaciones enviadas.")
            else:
                try:
                    NewsService.schedule(n, _parse_dt(publish_at))
                except (ValueError, TypeError):
                    messages.error(request, "Fecha u hora de publicacion invalida.")
                    return
                messages.success(request, f"Noticia '{n.title}' programada.")
        else:
            n.status = status
            n.save()
            messages.success(request, f"Noticia '{n.title}' actualizada.")
        log_event(request.user, "admin.news_edit", "NewsPost", n.id)

    def _action_delete_news(self, request):
        news_id = request.POST.get("news_id")
        n = get_object_or_404(NewsPost, id=news_id)
        title = n.title
        n.delete()
        messages.success(request, f"Noticia '{title}' eliminada.")
        log_event(request.user, "admin.news_delete", "NewsPost", int(news_id))

    def _action_toggle_slider_news(self, request):
        """B7/B9: quitar/poner en el slider unico del home."""
        n = get_object_or_404(NewsPost, id=request.POST.get("news_id"))
        n.in_slider = not n.in_slider
        n.save(update_fields=["in_slider"])
        state = "visible en" if n.in_slider else "fuera de"
        messages.success(request, f"Noticia '{n.title}' ahora esta {state} el slider.")
        log_event(request.user, "admin.news_slider_toggle", "NewsPost", n.id)

    # --- helpers -----------------------------------------------------------

    def _skill_level_from_post(self, request, fallback=None):
        if "required_skill_level_id" not in request.POST:
            return fallback
        raw = (request.POST.get("required_skill_level_id") or "").strip()
        if not raw:
            return None
        try:
            return SkillLevel.objects.get(id=int(raw), is_active=True)
        except (ValueError, TypeError, SkillLevel.DoesNotExist):
            messages.error(request, "Nivel requerido invalido.")
            return fallback

    def _set_event_categories(self, request, event):
        if "category_ids" not in request.POST:
            return
        event.categories.set(Category.objects.filter(id__in=_ids_from_post(request, "category_ids")))

    def _set_tournament_categories(self, request, tournament):
        if "category_ids" not in request.POST:
            return
        tournament.categories.set(
            Category.objects.filter(id__in=_ids_from_post(request, "category_ids"))
        )
