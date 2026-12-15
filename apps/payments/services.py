import logging
from decimal import Decimal

from django.db import transaction
from django.utils.translation import gettext

from apps.notifications.services import NotificationService
from apps.payments.models import Payment
from apps.security.services import log_event

logger = logging.getLogger(__name__)


class PaymentService:
    @staticmethod
    def _notify_admins_payment(payment):
        """F3: sales-alert email to the admin roles configured in Admin > Ajustes.

        Fires on every captured payment (transfer confirmed, cash recorded,
        cash collected, gateway confirm) so each sale/reservation reaches
        superadmin + dueno by default. Delivery (email, no push) lives in
        ``NotificationService.notify_admins``.
        """
        from apps.common.services import site_config
        from apps.common.timefmt import fmt_date, fmt_time
        from apps.notifications.tasks import notify_admins_task

        booking = payment.booking
        symbol = site_config().currency_symbol
        notify_admins_task.delay(
            "admin_payment_confirmed",
            {
                "user": payment.user.email if payment.user else "",
                "amount": f"{symbol}{payment.amount}",
                "method": payment.get_method_display(),
                "court": booking.court.name if booking else "",
                "date": fmt_date(booking.date) if booking else "",
                "time": fmt_time(booking.start_time) if booking else "",
                "payment_id": payment.id,
                "booking_id": booking.id if booking else "",
            },
        )

    @staticmethod
    def confirm(payment):
        payment.status = Payment.Status.CAPTURED
        payment.save(update_fields=["status", "updated_at"])
        log_event(payment.user, "payment.captured", "Payment", payment.id)
        NotificationService.notify(
            payment.user,
            "payment_success",
            data={"amount": f"${payment.amount}", "payment_id": payment.id},
        )
        PaymentService._notify_admins_payment(payment)
        return payment

    @staticmethod
    def fail(payment, reason=""):
        payment.status = Payment.Status.FAILED
        payment.save(update_fields=["status", "updated_at"])
        log_event(payment.user, "payment.failed", "Payment", payment.id, after={"reason": reason})
        NotificationService.notify(
            payment.user,
            "payment_failed",
            data={"amount": f"${payment.amount}", "payment_id": payment.id, "reason": reason},
        )
        return payment

    @staticmethod
    def record_transfer(booking, reference):
        payment = Payment.objects.create(
            booking=booking,
            user=booking.user,
            method=Payment.Method.TRANSFER,
            amount=booking.price,
            currency="USD",
            status=Payment.Status.PENDING_TRANSFER,
            reference=reference,
        )
        log_event(booking.user, "payment.transfer_recorded", "Payment", payment.id)
        from apps.notifications.tasks import notify_task

        notify_task.delay(
            booking.user_id,
            "transfer_pending",
            "",
            "",
            {
                "amount": f"${booking.price}",
                "booking_id": booking.id,
                "reference": reference or "",
            },
        )
        return payment

    @staticmethod
    def confirm_transfer(payment):
        """Mark a bank transfer as captured and confirm its booking.

        Idempotent: a double-click on the admin button, or two receptionists
        confirming the same receipt, must not send two notifications or
        re-run the booking transition.
        """
        with transaction.atomic():
            payment.refresh_from_db()
            if payment.status == Payment.Status.CAPTURED:
                return payment
            payment.status = Payment.Status.CAPTURED
            payment.save(update_fields=["status", "updated_at"])
            if payment.booking and payment.booking.status == "pending_payment":
                payment.booking.transition_to("confirmed")
        log_event(payment.user, "payment.transfer_confirmed", "Payment", payment.id)
        NotificationService.notify(
            payment.user,
            "transfer_confirmed",
            data={"amount": f"${payment.amount}", "payment_id": payment.id},
        )
        PaymentService._notify_admins_payment(payment)
        return payment

    @staticmethod
    def reject_transfer(payment, reason):
        """Reject a pending bank transfer. Refuses payments already processed."""
        payment.refresh_from_db()
        if payment.status not in (
            Payment.Status.PENDING,
            Payment.Status.PENDING_TRANSFER,
        ):
            raise ValueError(
                gettext("El pago #{payment_id} ya fue procesado.").format(payment_id=payment.id)
            )
        payment.status = Payment.Status.FAILED
        payment.rejection_reason = reason
        payment.save(update_fields=["status", "rejection_reason", "updated_at"])
        log_event(
            payment.user,
            "payment.transfer_rejected",
            "Payment",
            payment.id,
            after={"rejection_reason": reason},
        )
        NotificationService.notify(
            payment.user,
            "transfer_rejected",
            data={
                "amount": f"${payment.amount}",
                "payment_id": payment.id,
                "reason": reason,
            },
        )
        return payment

    @staticmethod
    def _record_cash_payment(booking, amount, on_arrival=False):
        """Create a cash Payment and notify the player.

        ``on_arrival`` is the client "Pago en el establecimiento" path: the
        payment stays open until staff collects it, the booking is confirmed up
        front and admins get an immediate alert.
        """
        # The app cannot promise a single tap: on a slow network a repeat tap
        # looks exactly like "nothing happened yet". So a repeat request returns
        # the payment that already exists instead of charging the player and
        # notifying them again — production booking #20 collected six cash
        # payments from one reservation this way. The booking row is locked so
        # two racing taps cannot both pass the check, the same guarantee
        # confirm_transfer already gives.
        from apps.bookings.models import Booking

        with transaction.atomic():
            locked = Booking.objects.select_for_update().get(pk=booking.pk)
            already_paid = (
                Payment.objects.filter(booking=locked, method=Payment.Method.CASH)
                .exclude(status=Payment.Status.REFUNDED)
                .order_by("id")
                .first()
            )
            if already_paid is not None:
                return already_paid
            payment = Payment.objects.create(
                booking=locked,
                user=locked.user,
                method=Payment.Method.CASH,
                amount=amount,
                currency="USD",
                status=Payment.Status.PENDING if on_arrival else Payment.Status.CAPTURED,
            )
            if on_arrival and locked.status == "pending_payment":
                # If the booking cannot be confirmed (cancelled in a race, say),
                # roll back so there is no orphan Payment row left behind.
                locked.transition_to("confirmed")
            booking.status = locked.status
        log_event(
            booking.user,
            "payment.cash_on_arrival" if on_arrival else "payment.cash_recorded",
            "Payment",
            payment.id,
        )
        # Tell the player which thing actually happened. Paying at the venue
        # is not a payment yet — only a recorded cash payment is.
        if on_arrival:
            from apps.common.timefmt import fmt_date, fmt_time

            NotificationService.notify(
                booking.user,
                "payment_cash_on_arrival",
                data={
                    "amount": f"${amount}",
                    "court": booking.court.name,
                    "date": fmt_date(booking.date),
                    "time": fmt_time(booking.start_time),
                    "duration": booking.duration_minutes,
                    "payment_id": payment.id,
                    "booking_id": booking.id,
                },
            )
        else:
            NotificationService.notify(
                booking.user,
                "payment_cash_collected",
                data={"amount": f"${amount}", "payment_id": payment.id},
            )
        if on_arrival:
            from apps.notifications.tasks import notify_admins_task

            notify_admins_task.delay(
                "admin_cash_booking",
                {
                    "user": booking.user.email,
                    "court": booking.court.name,
                    "date": str(booking.date),
                    "time": str(booking.start_time),
                    "amount": f"${amount}",
                    "booking_id": booking.id,
                },
            )
        else:
            # Cash recorded at the counter: the sale is done, so the
            # sales-alert email goes out too (F3).
            PaymentService._notify_admins_payment(payment)
        return payment

    @staticmethod
    def collect_cash(payment):
        """Staff collected the cash for a 'Pago en el establecimiento' booking.

        The client's booking is only really confirmed once this happens, so
        the money and the notification both move here — not at booking time.
        """
        if payment.method != Payment.Method.CASH:
            raise ValueError(gettext("Solo se puede cobrar en efectivo"))
        if payment.status != Payment.Status.PENDING:
            raise ValueError(gettext("Este pago ya fue registrado"))
        with transaction.atomic():
            payment.status = Payment.Status.CAPTURED
            payment.save(update_fields=["status", "updated_at"])
            if payment.booking and payment.booking.status != "confirmed":
                payment.booking.transition_to("confirmed")
        from apps.security.services import log_event

        log_event(payment.user, "payment.cash_collected", "Payment", payment.id)
        from apps.common.timefmt import fmt_date, fmt_time

        NotificationService.notify(
            payment.user,
            "payment_cash_collected",
            data={
                "amount": f"${payment.amount}",
                "court": payment.booking.court.name if payment.booking else "",
                "date": fmt_date(payment.booking.date) if payment.booking else "",
                "time": fmt_time(payment.booking.start_time) if payment.booking else "",
                "payment_id": payment.id,
            },
        )
        # Money collected at the venue: the sales alert goes out here too (F3).
        PaymentService._notify_admins_payment(payment)
        return payment

    @staticmethod
    def record_cash(booking, amount):
        """Staff recording cash already collected at the venue."""
        return PaymentService._record_cash_payment(booking, amount, on_arrival=False)

    @staticmethod
    def record_cash_on_arrival(booking, amount):
        """Client chose "Pago en el establecimiento"."""
        return PaymentService._record_cash_payment(booking, amount, on_arrival=True)

    @staticmethod
    def refund(payment, amount):
        """Process a refund: transfer/cash payments are marked as refunded.

        Bounded: refuses non-positive amounts, amounts above what was captured,
        and a second refund of the same payment.
        """
        payment.refresh_from_db()
        if payment.status == Payment.Status.REFUNDED:
            raise ValueError(
                gettext("El pago #{payment_id} ya fue reembolsado.").format(payment_id=payment.id)
            )
        try:
            amount = Decimal(str(amount))
            captured = Decimal(str(payment.amount))
        except Exception as err:
            raise ValueError(gettext("Monto de reembolso invalido.")) from err
        if amount <= 0:
            raise ValueError(gettext("El monto del reembolso debe ser mayor que cero."))
        if amount > captured:
            raise ValueError(
                gettext("No se puede reembolsar ${amount} de un pago de ${captured}.").format(
                    amount=amount, captured=captured
                )
            )
        payment.status = Payment.Status.REFUNDED
        payment.save(update_fields=["status", "updated_at"])
        log_event(payment.user, "payment.refund", "Payment", payment.id)
        NotificationService.notify(
            payment.user,
            "payment_refunded",
            data={"amount": f"${amount}", "payment_id": payment.id},
        )
        return payment
