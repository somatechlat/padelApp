"""Admin → Tarifas: price bands per court, per day, per hour range.

Moved here from `views/settings.py` (Ajustes) so the operator manages the
club's tariffs in one place. Prices are PER PERSON per hour; the total for a
reservation is ``rate x players x hours`` and the one person who books pays
it in full. Any hour range (or none = all day) can carry a price, for a
specific day or a day group (entre semana / fin de semana), on one court or
all of them. Where no band matches, the court's own base price applies.
"""

from datetime import datetime, time
from decimal import Decimal

from django.contrib import messages
from django.core.exceptions import ValidationError
from django.shortcuts import get_object_or_404, redirect
from django.views.generic import TemplateView

from apps.adminpanel.mixins import FinanceRequiredMixin
from apps.courts.models import Court, Venue
from apps.pricing.models import PriceRule
from apps.security.services import log_event


def _parse_time(raw):
    """Blank -> None. 'HH:MM' or 'HH:MM:SS' from <input type="time">, else raise."""
    raw = (raw or "").strip()
    if not raw:
        return None
    for fmt in ("%H:%M:%S", "%H:%M"):
        try:
            return datetime.strptime(raw, fmt).time()
        except ValueError:
            pass
    raise ValueError(raw)


def _parse_amount(raw):
    """Blank -> None. Anything unparseable or negative raises, so no default is applied."""
    raw = (raw or "").strip()
    if not raw:
        return None
    try:
        amount = Decimal(raw)
    except ArithmeticError:
        raise ValueError(raw) from None
    if not amount.is_finite() or amount < 0:
        raise ValueError(raw) from None
    return amount


def _read_pricerule(request):
    """Read the price-band form into a dict. Raises ValueError carrying a user message.

    A band states a court, a day, a time window and exactly one way to express
    its price: an absolute per-person hourly amount, or a multiplier over the
    court's base price.
    """
    name = (request.POST.get("name") or "").strip()
    if not name:
        raise ValueError("El nombre de la tarifa es obligatorio.")

    scope = request.POST.get("scope") or PriceRule.Scope.ALL
    if scope not in PriceRule.Scope.values:
        raise ValueError("El ambito de dias no es valido.")

    day_raw = (request.POST.get("day_of_week") or "").strip()
    if day_raw:
        try:
            day_of_week = int(day_raw)
        except ValueError:
            day_of_week = -1
        if day_of_week not in (0, 1, 2, 3, 4, 5, 6):
            raise ValueError("El dia especificado no es valido.")
    else:
        day_of_week = None

    court_raw = (request.POST.get("court") or "").strip()
    court_id = None
    if court_raw:
        if not Court.objects.filter(pk=court_raw).exists():
            raise ValueError("La cancha seleccionada no existe.")
        court_id = int(court_raw)

    try:
        start_time = _parse_time(request.POST.get("start_time"))
        end_time = _parse_time(request.POST.get("end_time"))
        price = _parse_amount(request.POST.get("price"))
        multiplier = _parse_amount(request.POST.get("multiplier"))
        priority = int((request.POST.get("priority") or "").strip() or 10)
    except (ValueError, ArithmeticError):
        raise ValueError("Horario, precio, multiplicador o prioridad invalidos.") from None

    if (start_time is None) != (end_time is None):
        raise ValueError("Indique la hora de inicio y la hora de fin, o ninguna de las dos.")
    if start_time and end_time and start_time >= end_time:
        raise ValueError("La hora de fin debe ser posterior a la hora de inicio.")
    if price is None and multiplier is None:
        raise ValueError("Indique el precio por persona/hora o el multiplicador.")
    if price is not None and multiplier is not None:
        raise ValueError("Indique el precio por persona/hora o el multiplicador, no ambos.")
    if priority < 0:
        raise ValueError("La prioridad no puede ser negativa.")

    return {
        "name": name,
        "court_id": court_id,
        "zone": request.POST.get("zone") or PriceRule.Zone.VALLE,
        "scope": scope,
        "day_of_week": day_of_week,
        "court_type": request.POST.get("court_type") or None,
        "start_time": start_time,
        "end_time": end_time,
        "price": price,
        "multiplier": multiplier,
        "priority": priority,
    }


def _windows_overlap(a_start, a_end, b_start, b_end):
    """None window = all day. Two windows overlap unless one ends where the other starts."""
    a_s = a_start or time.min
    a_e = a_end or time.max
    b_s = b_start or time.min
    b_e = b_end or time.max
    return a_s < b_e and b_s < a_e


def _assert_no_overlap(fields, exclude_id=None):
    """Reject a band that duplicates another one's court + days + hours.

    Without this, two bands for the same court/day/window would make the
    price depend on insertion order. Overlaps across different day selections
    (e.g. 'Lunes' vs 'Entre semana') are fine: the more specific day wins.
    """
    same_selection = PriceRule.objects.filter(
        court_id=fields["court_id"],
        day_of_week=fields["day_of_week"],
        scope=fields["scope"],
    )
    if exclude_id is not None:
        same_selection = same_selection.exclude(pk=exclude_id)
    for other in same_selection:
        if _windows_overlap(
            fields["start_time"], fields["end_time"], other.start_time, other.end_time
        ):
            raise ValueError(
                f"El horario se traslapa con la tarifa '{other.name}' "
                f"({other.day_scope_display}) en la misma cancha. "
                f"Edite esa tarifa o elija otro horario."
            )


class TariffsAdminView(FinanceRequiredMixin, TemplateView):
    """Price bands per court — dueno/superadmin only."""

    template_name = "adminpanel/tariffs.html"

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        rules = PriceRule.objects.select_related("court").order_by(
            "court_id", "day_of_week", "start_time"
        )
        generic = [r for r in rules if r.court_id is None]
        ctx["generic_rules"] = generic
        ctx["courts"] = [
            {"court": c, "rules": [r for r in rules if r.court_id == c.id]}
            for c in Court.objects.order_by("name")
        ]
        ctx["weekdays"] = [
            (0, "Lunes"),
            (1, "Martes"),
            (2, "Miercoles"),
            (3, "Jueves"),
            (4, "Viernes"),
            (5, "Sabado"),
            (6, "Domingo"),
        ]
        ctx["venues"] = Venue.objects.all()
        return ctx

    def post(self, request, *args, **kwargs):
        action = request.POST.get("action") or ""
        handler = getattr(self, f"_action_{action}", None)
        if handler is None:
            messages.error(request, "Accion no valida.")
        else:
            handler(request)
        return redirect("adminpanel:tariffs")

    @staticmethod
    def _venue():
        venue = Venue.objects.first()
        if not venue:
            venue = Venue.objects.create(name="Andes Padel Club", address="Ambato")
        return venue

    def _action_create_pricerule(self, request):
        try:
            fields = _read_pricerule(request)
            _assert_no_overlap(fields)
            rule = PriceRule(venue=self._venue(), **fields)
            rule.full_clean()
        except ValueError as exc:
            messages.error(request, str(exc))
            return
        except ValidationError as exc:
            messages.error(request, " ".join(exc.messages))
            return
        rule.save()
        messages.success(request, f"Tarifa '{rule.name}' creada.")
        log_event(request.user, "admin.pricerule_create", "PriceRule", rule.id)

    def _action_edit_pricerule(self, request):
        rule = get_object_or_404(PriceRule, id=request.POST.get("pricerule_id"))
        try:
            fields = _read_pricerule(request)
            _assert_no_overlap(fields, exclude_id=rule.id)
        except ValueError as exc:
            messages.error(request, str(exc))
            return
        for key, value in fields.items():
            setattr(rule, key, value)
        try:
            rule.full_clean()
        except ValidationError as exc:
            messages.error(request, " ".join(exc.messages))
            return
        rule.save()
        messages.success(request, f"Tarifa '{rule.name}' actualizada.")
        log_event(request.user, "admin.pricerule_edit", "PriceRule", rule.id)

    def _action_toggle_pricerule(self, request):
        rule = get_object_or_404(PriceRule, id=request.POST.get("pricerule_id"))
        rule.active = not rule.active
        rule.save(update_fields=["active"])
        estado = "activada" if rule.active else "desactivada"
        messages.success(request, f"Tarifa '{rule.name}' {estado}.")
        log_event(
            request.user,
            "admin.pricerule_toggle",
            "PriceRule",
            rule.id,
            after={"active": rule.active},
        )

    def _action_delete_pricerule(self, request):
        pricerule_id = request.POST.get("pricerule_id")
        r = get_object_or_404(PriceRule, id=pricerule_id)
        name = r.name
        r.delete()
        messages.success(request, f"Tarifa '{name}' eliminada.")
        log_event(request.user, "admin.pricerule_delete", "PriceRule", int(pricerule_id))
