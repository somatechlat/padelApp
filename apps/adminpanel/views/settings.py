from decimal import Decimal

from django.contrib import messages
from django.shortcuts import get_object_or_404, redirect
from django.views.generic import TemplateView

from apps.adminpanel.mixins import FinanceRequiredMixin
from apps.adminpanel.views.common import validate_image_upload
from apps.common.models import SiteConfig
from apps.courts.models import Venue
from apps.notifications.models import EmailTemplate
from apps.policies.models import CancellationPolicy
from apps.pricing.models import Holiday
from apps.security.services import log_event

# Languages the email texts are editable in (settings.LANGUAGES).
EMAIL_TEMPLATE_LANGS = ("es", "en")


class SettingsAdminView(FinanceRequiredMixin, TemplateView):
    """Bank details, club info and cancellation policies — dueno/superadmin only.

    Price bands live in Admin > Tarifas (`views/tariffs.py`).
    """

    template_name = "adminpanel/settings.html"

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["policies"] = CancellationPolicy.objects.all()
        ctx["holidays"] = Holiday.objects.all().order_by("date")
        ctx["club"] = Venue.objects.first() or Venue.objects.create(
            name="Andes Padel Club", address=""
        )
        # F9: sales-alert role checkboxes. F5/F6: editable email texts.
        ctx["site_config"] = SiteConfig.load()
        ctx["email_template_rows"] = self._email_template_rows()
        return ctx

    def post(self, request, *args, **kwargs):
        # Per-row "Restaurar textos" button inside the big form: it posts
        # reset_key=<key> and must win over the form's save action.
        if request.POST.get("reset_key"):
            self._action_reset_email_template(request)
            return redirect("adminpanel:settings")
        action = request.POST.get("action") or ""
        handler = getattr(self, f"_action_{action}", None)
        if handler is None:
            messages.error(request, "Accion no valida.")
        else:
            handler(request)
        return redirect("adminpanel:settings")

    @staticmethod
    def _venue():
        venue = Venue.objects.first()
        if not venue:
            venue = Venue.objects.create(name="Andes Padel Club", address="Ambato")
        return venue

    def _action_update_club(self, request):
        venue = self._venue()
        self._apply_club_contact_fields(request, venue)
        self._apply_club_i18n_fields(request, venue)
        logo_error = self._apply_club_logo(request, venue)
        if logo_error:
            messages.error(request, logo_error)
            return
        venue.save()
        messages.success(request, "Informacion del club actualizada.")
        log_event(request.user, "admin.club_update", "Venue", venue.id)

    @staticmethod
    def _apply_club_contact_fields(request, venue):
        venue.name = request.POST.get("name", venue.name)
        venue.address = request.POST.get("address", venue.address)
        venue.maps_query = request.POST.get("maps_query", venue.maps_query)
        venue.maps_url = request.POST.get("maps_url", venue.maps_url)
        venue.phone = request.POST.get("phone", venue.phone)
        venue.email = request.POST.get("email", venue.email)
        venue.whatsapp_number = request.POST.get("whatsapp_number", venue.whatsapp_number)
        venue.whatsapp_message = request.POST.get("whatsapp_message", venue.whatsapp_message)
        venue.instagram_url = request.POST.get("instagram_url", venue.instagram_url)
        venue.booking_alert_email = request.POST.get(
            "booking_alert_email", venue.booking_alert_email
        ).strip()
        venue.bank_name = request.POST.get("bank_name", venue.bank_name)
        venue.bank_account_number = request.POST.get(
            "bank_account_number", venue.bank_account_number
        )
        venue.bank_account_holder = request.POST.get(
            "bank_account_holder", venue.bank_account_holder
        )
        venue.bank_account_code = request.POST.get("bank_account_code", venue.bank_account_code)
        venue.bank_extra = request.POST.get("bank_extra", venue.bank_extra)

    @staticmethod
    def _apply_club_i18n_fields(request, venue):
        section = dict(venue.home_section_title_i18n or {})
        greeting = dict(venue.home_greeting_tagline_i18n or {})
        for lang in ("es", "en"):
            if f"home_section_title_{lang}" in request.POST:
                section[lang] = request.POST.get(f"home_section_title_{lang}", "").strip()
            if f"home_greeting_tagline_{lang}" in request.POST:
                greeting[lang] = request.POST.get(f"home_greeting_tagline_{lang}", "").strip()
        venue.home_section_title_i18n = {k: v for k, v in section.items() if v}
        venue.home_greeting_tagline_i18n = {k: v for k, v in greeting.items() if v}

    @staticmethod
    def _apply_club_logo(request, venue):
        image = request.FILES.get("logo")
        if image:
            image_error = validate_image_upload(image, field_label="logo")
            if image_error:
                return image_error
            venue.logo = image
        if request.POST.get("remove_logo") == "1":
            if venue.logo:
                venue.logo.delete(save=False)
            venue.logo = None
        return None

    def _action_create_policy(self, request):
        try:
            free_window = int(request.POST.get("free_window_hours", 24))
            penalty = Decimal(request.POST.get("penalty_ratio", "0.50"))
            no_show = Decimal(request.POST.get("no_show_ratio", "1.00"))
            hold_minutes = int(request.POST.get("hold_minutes", 10))
            max_holds = int(request.POST.get("max_holds_per_user", 5))
        except (ValueError, TypeError, ArithmeticError):
            messages.error(request, "Valores de politica invalidos.")
            return
        CancellationPolicy.objects.create(
            venue=self._venue(),
            free_window_hours=free_window,
            penalty_ratio=penalty,
            no_show_ratio=no_show,
            hold_minutes=hold_minutes,
            max_holds_per_user=max_holds,
        )
        messages.success(request, "Politica de cancelacion creada.")
        log_event(request.user, "admin.policy_create", "CancellationPolicy", 0)

    def _action_edit_policy(self, request):
        p = get_object_or_404(CancellationPolicy, id=request.POST.get("policy_id"))
        try:
            p.free_window_hours = int(request.POST.get("free_window_hours", p.free_window_hours))
            p.penalty_ratio = Decimal(request.POST.get("penalty_ratio", str(p.penalty_ratio)))
            p.no_show_ratio = Decimal(request.POST.get("no_show_ratio", str(p.no_show_ratio)))
            p.hold_minutes = int(request.POST.get("hold_minutes", p.hold_minutes))
            p.max_holds_per_user = int(request.POST.get("max_holds_per_user", p.max_holds_per_user))
        except (ValueError, TypeError, ArithmeticError):
            messages.error(request, "Valores de politica invalidos.")
            return
        p.save()
        messages.success(request, "Politica actualizada.")
        log_event(request.user, "admin.policy_edit", "CancellationPolicy", p.id)

    def _action_delete_policy(self, request):
        policy_id = request.POST.get("policy_id")
        p = get_object_or_404(CancellationPolicy, id=policy_id)
        p.delete()
        messages.success(request, "Politica eliminada.")
        log_event(request.user, "admin.policy_delete", "CancellationPolicy", int(policy_id))

    def _action_create_holiday(self, request):
        h = Holiday.objects.create(
            venue=self._venue(),
            date=request.POST.get("date", ""),
            name=request.POST.get("name", ""),
        )
        messages.success(request, f"Feriado '{h.name}' creado.")
        log_event(request.user, "admin.holiday_create", "Holiday", h.id)

    def _action_delete_holiday(self, request):
        holiday_id = request.POST.get("holiday_id")
        h = get_object_or_404(Holiday, id=holiday_id)
        h.delete()
        messages.success(request, "Feriado eliminado.")
        log_event(request.user, "admin.holiday_delete", "Holiday", int(holiday_id))

    # --- F9: sales alerts by email ---------------------------------------

    def _action_update_notify_roles(self, request):
        """Tick which staff roles get the sales-alert email (F9).

        superadmin + dueno are on by default (decided 2026-12-15); gerente and
        recepcionista are opt-in.
        """
        config = SiteConfig.load()
        config.notify_sales_superadmin = request.POST.get("notify_sales_superadmin") == "1"
        config.notify_sales_dueno = request.POST.get("notify_sales_dueno") == "1"
        config.notify_sales_gerente = request.POST.get("notify_sales_gerente") == "1"
        config.notify_sales_recepcionista = request.POST.get("notify_sales_recepcionista") == "1"
        config.save(
            update_fields=[
                "notify_sales_superadmin",
                "notify_sales_dueno",
                "notify_sales_gerente",
                "notify_sales_recepcionista",
                "updated_at",
            ]
        )
        messages.success(request, "Avisos de ventas por correo actualizados.")
        log_event(request.user, "admin.notify_roles_update", "SiteConfig", config.id)

    # --- App contract config.time_groups ---------------------------------

    def _action_update_app_config(self, request):
        """Edit the hour boundaries the app uses to group the booking grid.

        Invalid input is rejected with an explicit message — the app refuses
        to start without sane values, so silent acceptance would break it.
        """
        config = SiteConfig.load()
        try:
            morning = int(request.POST.get("morning_until_hour", ""))
            afternoon = int(request.POST.get("afternoon_until_hour", ""))
        except (TypeError, ValueError):
            messages.error(request, "Los horarios deben ser horas enteras (0-23).")
            return
        if not (0 <= morning <= 23) or not (0 <= afternoon <= 23):
            messages.error(request, "Los horarios deben estar entre 0 y 23.")
            return
        if afternoon <= morning:
            messages.error(
                request,
                "La tarde debe terminar despues de la manana (ej. manana 12, tarde 18).",
            )
            return
        config.morning_until_hour = morning
        config.afternoon_until_hour = afternoon
        config.save(
            update_fields=[
                "morning_until_hour",
                "afternoon_until_hour",
                "updated_at",
            ]
        )
        messages.success(request, "Agrupacion de horarios de la app actualizada.")
        log_event(request.user, "admin.app_config_update", "SiteConfig", config.id)

    # --- F5/F6: editable email texts ------------------------------------

    @staticmethod
    def _email_template_keys():
        from apps.notifications.services import MESSAGE_TEMPLATES

        return list(MESSAGE_TEMPLATES.keys()) + list(EmailTemplate.SHELL_KEYS)

    @staticmethod
    def _email_template_rows():
        """One row per editable template key, with its es/en values."""
        keys = SettingsAdminView._email_template_keys()
        existing = {(tpl.key, tpl.language): tpl for tpl in EmailTemplate.objects.all()}
        rows = []
        for key in keys:
            row = {"key": key, "shell": key in EmailTemplate.SHELL_KEYS, "langs": []}
            for lang in EMAIL_TEMPLATE_LANGS:
                tpl = existing.get((key, lang))
                row["langs"].append(
                    {
                        "code": lang,
                        "subject": tpl.subject if tpl else "",
                        "body_text": tpl.body_text if tpl else "",
                        "body_html": tpl.body_html if tpl else "",
                    }
                )
            rows.append(row)
        return rows

    def _action_save_email_templates(self, request):
        """Save the edited email texts (F5/F6) — the row is the source of truth.

        NO SILENT FALLBACKS: an edited row IS the email's content, so asunto +
        cuerpo are required (a broken row would fail the send later). A row
        submitted incomplete is refused with a clear message and left
        untouched. Use "Restaurar textos" to bring a template back to the
        system defaults.
        """
        allowed = set(self._email_template_keys())
        saved = 0
        for key in request.POST.getlist("template_key"):
            if key not in allowed:
                continue
            is_shell = key in EmailTemplate.SHELL_KEYS
            for lang in EMAIL_TEMPLATE_LANGS:
                subject = request.POST.get(f"tpl_{key}_{lang}_subject", "").strip()
                body_text = request.POST.get(f"tpl_{key}_{lang}_body_text", "").strip()
                body_html = request.POST.get(f"tpl_{key}_{lang}_body_html", "").strip()
                if is_shell:
                    subject = ""
                    body_html = ""
                    problems = [] if body_text else ["cuerpo"]
                else:
                    problems = []
                    if not subject:
                        problems.append("asunto")
                    if not body_text:
                        problems.append("cuerpo")
                if problems:
                    messages.error(
                        request,
                        f"Plantilla '{key}' [{lang}]: falta {' y '.join(problems)}. "
                        "No se guardo; usa 'Restaurar textos' para volver a los textos del sistema.",
                    )
                    continue
                template, _created = EmailTemplate.objects.get_or_create(
                    key=key, language=lang
                )
                template.subject = subject[:200]
                template.body_text = body_text
                template.body_html = body_html
                template.save()
                saved += 1
        messages.success(request, f"Textos de correos actualizados ({saved} plantillas).")
        log_event(request.user, "admin.email_templates_update", "EmailTemplate", saved)

    def _action_reset_email_template(self, request):
        """Restore one template's texts to the system defaults (both languages).

        Explicit admin action: the rows are re-seeded from the code defaults
        (the seed values), which is the only time built-in text is used again.
        """
        from apps.notifications.services import seed_email_templates

        key = request.POST.get("reset_key", "")
        if key not in set(self._email_template_keys()):
            messages.error(request, "Plantilla no valida.")
            return
        deleted, _rows = EmailTemplate.objects.filter(key=key).delete()
        created = seed_email_templates(keys=[key])
        messages.success(request, f"Plantilla '{key}' restaurada a los textos del sistema.")
        log_event(
            request.user, "admin.email_template_reset", "EmailTemplate", len(created) or deleted
        )
