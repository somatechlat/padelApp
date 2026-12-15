import csv

from django.contrib import messages
from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied
from django.db.models import Q
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect
from django.utils import timezone
from django.utils.translation import gettext as _
from django.views.generic import ListView

from apps.adminpanel.admin_base import FINANCIAL_ROLES, MANAGER_ROLES
from apps.adminpanel.mixins import StaffRequiredMixin, require_roles, role_level, user_role
from apps.events.models import Category, ChangeRequest
from apps.events.services import ChangeRequestService
from apps.security.services import log_event
from apps.users.models import Role as UserRole
from apps.users.models import SkillLevel
from apps.users.models import Status as UserStatus
from apps.users.services import set_user_status

User = get_user_model()


def _birthday_months():
    """(this_year, this_month), (next_year, next_month) for H1's two cards."""
    today = timezone.localdate()
    this = (today.year, today.month)
    if today.month == 12:
        nxt = (today.year + 1, 1)
    else:
        nxt = (today.year, today.month + 1)
    return this, nxt


class UsersAdminView(StaffRequiredMixin, ListView):
    template_name = "adminpanel/users.html"
    context_object_name = "users_list"
    paginate_by = 30
    model = User

    def get_queryset(self):
        qs = User.objects.all().order_by("-date_joined")
        role = self.request.GET.get("role", "")
        status_val = self.request.GET.get("status", "")
        q = self.request.GET.get("q", "")
        bmonth = self.request.GET.get("bmonth", "")
        if role:
            qs = qs.filter(role=role)
        if status_val:
            qs = qs.filter(status=status_val)
        if q:
            qs = qs.filter(Q(email__icontains=q) | Q(full_name__icontains=q))
        # H1: filtro de cumpleanos por mes (?bmonth=this|next). El anio de
        # nacimiento no importa: el cumpleanos se repite cada anio.
        this, nxt = _birthday_months()
        if bmonth == "this":
            qs = qs.filter(birth_date__month=this[1])
        elif bmonth == "next":
            qs = qs.filter(birth_date__month=nxt[1])
        return qs

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        this, nxt = _birthday_months()
        ctx["bmonth"] = self.request.GET.get("bmonth", "")
        ctx["bday_this"] = self._birthday_card(*this)
        ctx["bday_next"] = self._birthday_card(*nxt)
        ctx["bday_this"]["url"] = self._toggle_bmonth_url("this")
        ctx["bday_next"]["url"] = self._toggle_bmonth_url("next")
        # H1: el CSV lleva correos de clientes — solo dueno/superadmin.
        ctx["can_export_csv"] = user_role(self.request.user) in FINANCIAL_ROLES
        # A5: combos editables de NIVEL y CATEGORIA por fila.
        ctx["skill_levels"] = SkillLevel.objects.filter(is_active=True)
        ctx["categories"] = Category.objects.filter(is_active=True)
        # A3: solicitudes de cambio de nivel/categoria pendientes.
        ctx["change_requests"] = ChangeRequest.objects.filter(
            status=ChangeRequest.Status.PENDING
        ).select_related("user", "requested_skill_level", "requested_category")
        return ctx

    def _birthday_card(self, year, month):
        """Cumpleanos del mes (cualquier anio de nacimiento): dias + total."""
        days = sorted(
            User.objects.filter(birth_date__month=month).values_list(
                "birth_date__day", flat=True
            )
        )
        return {"year": year, "month": month, "days": days, "count": len(days)}

    def _toggle_bmonth_url(self, value):
        """Link de la card: activa el filtro ?bmonth=... o lo quita (toggle)."""
        params = self.request.GET.copy()
        if params.get("bmonth") == value:
            params.pop("bmonth", None)
        else:
            params["bmonth"] = value
        qs = params.urlencode()
        return f"?{qs}" if qs else "?"

    def get(self, request, *args, **kwargs):
        # H1: exportacion CSV filtrada — emails de clientes es solo dueno/superadmin.
        if request.GET.get("export") == "csv":
            return self._export_csv(request)
        return super().get(request, *args, **kwargs)

    def _export_csv(self, request):
        require_roles(request, FINANCIAL_ROLES)
        response = HttpResponse(content_type="text/csv")
        response["Content-Disposition"] = 'attachment; filename="andes_padel_usuarios.csv"'
        writer = csv.writer(response)
        writer.writerow(
            ["ID", "Email", "Nombre", "Nivel", "Categoria", "Nacimiento", "Telefono", "Rol", "Estado", "Registro"]
        )
        for u in self.get_queryset().select_related("skill_level", "category")[:1000]:
            writer.writerow(
                [
                    u.id,
                    u.email,
                    u.full_name,
                    u.skill_level.name if u.skill_level_id else "",
                    u.category.name if u.category_id else "",
                    u.birth_date.isoformat() if u.birth_date else "",
                    u.phone,
                    u.get_role_display(),
                    u.get_status_display(),
                    u.date_joined.strftime("%Y-%m-%d"),
                ]
            )
        return response

    def post(self, request, *args, **kwargs):
        action = request.POST.get("action") or ""
        handler = getattr(self, f"_action_{action}", None)
        if handler is None:
            messages.error(request, "Accion no valida.")
        else:
            handler(request)
        return redirect(request.get_full_path())

    def _action_change_role(self, request):
        require_roles(request, FINANCIAL_ROLES)
        target_user = get_object_or_404(User, id=request.POST.get("user_id"))
        new_role = request.POST.get("role")
        if new_role not in UserRole.values:
            messages.error(request, "Rol invalido.")
            return
        if role_level(new_role) > role_level(request.user.role):
            # Privilege escalation is an attack, not a typo: 403, not a flash.
            raise PermissionDenied(_("No puedes asignar un rol superior al tuyo."))
        if (
            target_user.role == "superadmin"
            and new_role != "superadmin"
            and not User.objects.filter(role="superadmin").exclude(pk=target_user.pk).exists()
        ):
            messages.error(
                request,
                _("No puedes quitar el ultimo superadmin. Crea otro antes de degradar este."),
            )
            return
        target_user.role = new_role
        target_user.save(update_fields=["role"])
        messages.success(
            request, f"Rol de {target_user.email} actualizado a {target_user.get_role_display()}."
        )
        log_event(request.user, "admin.user_role_change", "User", target_user.id)

    def _action_change_status(self, request):
        # Suspending/activating an account is operational management, not
        # front-desk work — a receptionist must not be able to lock anyone out.
        require_roles(request, MANAGER_ROLES)
        target_user = get_object_or_404(User, id=request.POST.get("user_id"))
        new_status = request.POST.get("status")
        if new_status not in UserStatus.values:
            messages.error(request, "Estado invalido.")
            return
        # set_user_status keeps is_active in sync so a suspended account
        # cannot keep using outstanding JWTs.
        set_user_status(target_user, new_status)
        messages.success(
            request,
            f"Estado de {target_user.email} actualizado a {target_user.get_status_display()}.",
        )
        log_event(request.user, "admin.user_status_change", "User", target_user.id)

    # --- A5: NIVEL / CATEGORIA editables (solo admin) -----------------------

    def _action_change_skill(self, request):
        require_roles(request, MANAGER_ROLES)
        target_user = get_object_or_404(User, id=request.POST.get("user_id"))
        raw = (request.POST.get("skill_level_id") or "").strip()
        level = None
        if raw:
            level = SkillLevel.objects.filter(id=raw, is_active=True).first()
            if level is None:
                messages.error(request, "Nivel invalido.")
                return
        target_user.skill_level = level
        target_user.save(update_fields=["skill_level"])
        messages.success(
            request,
            f"Nivel de {target_user.email} actualizado a {level.name if level else '--'}.",
        )
        log_event(request.user, "admin.user_skill_change", "User", target_user.id)

    def _action_change_category(self, request):
        require_roles(request, MANAGER_ROLES)
        target_user = get_object_or_404(User, id=request.POST.get("user_id"))
        raw = (request.POST.get("category_id") or "").strip()
        category = None
        if raw:
            category = Category.objects.filter(id=raw, is_active=True).first()
            if category is None:
                messages.error(request, "Categoria invalida.")
                return
        target_user.category = category
        target_user.save(update_fields=["category"])
        messages.success(
            request,
            f"Categoria de {target_user.email} actualizada a {category.name if category else '--'}.",
        )
        log_event(request.user, "admin.user_category_change", "User", target_user.id)

    # --- A3: solicitudes de cambio de nivel/categoria -----------------------

    def _action_approve_change_request(self, request):
        require_roles(request, MANAGER_ROLES)
        change_request = get_object_or_404(
            ChangeRequest, id=request.POST.get("change_request_id")
        )
        try:
            ChangeRequestService.approve(change_request, request.user)
        except ValueError as exc:
            messages.error(request, str(exc))
            return
        messages.success(
            request, f"Solicitud de {change_request.user.email} aprobada y usuario notificado."
        )

    def _action_reject_change_request(self, request):
        require_roles(request, MANAGER_ROLES)
        change_request = get_object_or_404(
            ChangeRequest, id=request.POST.get("change_request_id")
        )
        try:
            ChangeRequestService.reject(change_request, request.user)
        except ValueError as exc:
            messages.error(request, str(exc))
            return
        messages.success(
            request, f"Solicitud de {change_request.user.email} rechazada y usuario notificado."
        )
