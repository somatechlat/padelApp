from datetime import timedelta

import pytest
from django.utils import timezone
from rest_framework import status

pytestmark = pytest.mark.django_db


@pytest.fixture
def confirmed_booking(court, client_user):
    from apps.bookings.services import BookingService
    from apps.courts.models import CourtSchedule

    for wd in range(7):
        CourtSchedule.objects.create(court=court, weekday=wd, open_time="08:00", close_time="22:00")
    day = timezone.localdate() + timedelta(days=3)
    b = BookingService.hold(client_user, court, day, "10:00", 60)
    BookingService.confirm(b)
    b.refresh_from_db()
    return b


class TestPaymentAPI:
    def test_client_cash_payment_is_recorded_as_on_arrival(self, client, confirmed_booking):
        """A client choosing cash owes at the venue: the payment is created
        PENDING, not captured."""
        resp = client.post(
            f"/api/bookings/{confirmed_booking.id}/payments/",
            {"method": "cash", "amount": "12.00"},
        )
        assert resp.status_code == status.HTTP_201_CREATED
        assert resp.data["method"] == "cash"
        assert resp.data["status"] == "pending"

    def test_unrecognized_method_is_a_hard_400(self, client, confirmed_booking):
        """No silent fallback to another method: unknown methods are refused."""
        for bad in ("card", "stripe", "", "bitcoin"):
            resp = client.post(
                f"/api/bookings/{confirmed_booking.id}/payments/",
                {"method": bad, "amount": "12.00"},
            )
            assert resp.status_code == status.HTTP_400_BAD_REQUEST, bad

    def test_client_cannot_confirm_transfer(self, client, confirmed_booking):
        from apps.payments.services import PaymentService

        payment = PaymentService.record_transfer(confirmed_booking, "REF-1")
        resp = client.post(f"/api/payments/{payment.id}/confirm-transfer/")
        assert resp.status_code in (status.HTTP_403_FORBIDDEN, status.HTTP_405_METHOD_NOT_ALLOWED)

    def test_staff_can_confirm_transfer(self, staff_client, confirmed_booking):
        from apps.payments.services import PaymentService

        payment = PaymentService.record_transfer(confirmed_booking, "REF-1")
        resp = staff_client.post(f"/api/payments/{payment.id}/confirm-transfer/")
        assert resp.status_code == status.HTTP_200_OK
        assert resp.data["status"] == "captured"

    def test_staff_can_record_cash(self, staff_client, confirmed_booking):
        resp = staff_client.post(
            f"/api/bookings/{confirmed_booking.id}/payments/",
            {"method": "cash", "amount": "12.00"},
        )
        assert resp.status_code == status.HTTP_201_CREATED
        assert resp.data["status"] == "captured"

    def test_staff_can_refund(self, staff_client, confirmed_booking):
        from apps.payments.services import PaymentService

        payment = PaymentService.record_cash(confirmed_booking, confirmed_booking.price)
        resp = staff_client.post(
            f"/api/payments/{payment.id}/refund/", {"amount": str(payment.amount)}
        )
        assert resp.status_code == status.HTTP_200_OK
        assert resp.data["status"] == "refunded"
