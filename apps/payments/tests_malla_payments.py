"""Malla rows E3 and F3 for the payments work (2026-12-15).

E3  a captured payment must read PAGADO everywhere it is shown.
F3  every confirmed sale (transfer, cash at the counter, cash collected)
    emails the roles configured in Admin > Ajustes (superadmin + dueno).
"""

from datetime import date, time
from decimal import Decimal
from unittest import mock

import pytest

from apps.payments.models import Payment
from apps.payments.services import PaymentService

pytestmark = pytest.mark.django_db

ADMIN_ROLES = ("superadmin", "dueno", "gerente")
ADMIN_EMAILS = {"superadmin@test.com", "dueno@test.com"}


@pytest.fixture
def user():
    from django.contrib.auth import get_user_model

    return get_user_model().objects.create_user(email="c@test.com", password="pass12345")


@pytest.fixture
def staff():
    from django.contrib.auth import get_user_model

    User = get_user_model()
    return {
        role: User.objects.create_user(email=f"{role}@test.com", password="p", role=role)
        for role in ADMIN_ROLES
    }


@pytest.fixture
def booking(user):
    from apps.bookings.models import Booking
    from apps.courts.models import Court, Venue

    venue = Venue.objects.create(name="Andes Padel")
    court = Court.objects.create(venue=venue, name="Cancha 1", price_base="15.00")
    return Booking.objects.create(
        user=user,
        court=court,
        date=date(2026, 12, 20),
        start_time=time(20, 0),
        end_time=time(21, 0),
        duration_minutes=60,
        players=4,
        price=Decimal("15.00"),
    )


@pytest.fixture
def payment(booking, user):
    return Payment.objects.create(
        booking=booking, user=user, method=Payment.Method.CASH, amount=Decimal("15.00")
    )


def _admin_mails(mailoutbox):
    return [mail for mail in mailoutbox if set(mail.to) & ADMIN_EMAILS]


class TestPagadoLabel:
    """E3 — 'captured' must read PAGADO in admin, dashboard, reports, API."""

    def test_captured_status_label_is_pagado(self, payment):
        payment.status = Payment.Status.CAPTURED
        assert payment.get_status_display() == "PAGADO"
        assert payment.status_label == "PAGADO"

    def test_the_label_is_pagado_not_capturado(self):
        from django.utils.translation import gettext as translate

        assert translate(Payment.Status.CAPTURED.label) == "PAGADO"
        assert "Capturado" not in Payment.Status.CAPTURED.label

    def test_serializer_exposes_status_label(self, payment):
        from apps.payments.serializers import PaymentSerializer

        payment.status = Payment.Status.CAPTURED
        payment.save(update_fields=["status"])
        data = PaymentSerializer(payment).data
        assert data["status"] == "captured"
        assert data["status_label"] == "PAGADO"


class TestPaymentSalesAlerts:
    """F3 — each confirmed sale emails the configured admin roles."""

    def test_confirm_alerts_the_roles(self, payment, staff, mailoutbox):
        PaymentService.confirm(payment)
        assert {mail.to[0] for mail in _admin_mails(mailoutbox)} == ADMIN_EMAILS

    def test_alert_is_the_payment_template(self, payment, staff, mailoutbox):
        PaymentService.confirm_transfer(payment)
        admin_mails = _admin_mails(mailoutbox)
        assert admin_mails, f"no admin alert in {[m.subject for m in mailoutbox]}"
        body = admin_mails[0].body
        assert "15.00" in body  # amount
        assert "Cancha 1" in body  # court
        assert "c@test.com" in body  # customer

    def test_cash_recorded_at_the_counter_alerts_too(self, booking, staff, mailoutbox):
        PaymentService.record_cash(booking, Decimal("15.00"))
        admin_mails = _admin_mails(mailoutbox)
        assert admin_mails
        assert all("15.00" in mail.body for mail in admin_mails)

    def test_cash_on_arrival_keeps_its_own_alert(self, booking, staff, mailoutbox):
        PaymentService.record_cash_on_arrival(booking, Decimal("15.00"))
        subjects = [mail.subject for mail in mailoutbox]
        assert any("establecimiento" in subject for subject in subjects), subjects

    def test_cash_collected_alerts_too(self, payment, staff, mailoutbox):
        assert payment.status == Payment.Status.PENDING
        PaymentService.collect_cash(payment)
        assert _admin_mails(mailoutbox)

    def test_push_is_for_the_customer_only(self, payment, staff, mailoutbox):
        from apps.notifications.services import NotificationService

        with mock.patch.object(NotificationService, "_send_push") as push:
            PaymentService.confirm(payment)
        # The customer's app may get a push; the admin alert never does.
        assert all(call.args[0] == payment.user for call in push.call_args_list)
        assert _admin_mails(mailoutbox), "the admin alert must go out by email"

    def test_tasks_stay_async_per_the_malla(self, payment, staff):
        with mock.patch("apps.notifications.tasks.notify_admins_task.delay") as delay:
            PaymentService.confirm(payment)
        delay.assert_called_once()
        assert delay.call_args[0][0] == "admin_payment_confirmed"
