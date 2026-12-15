"""Malla rows F1–F7 for the notifications work (2026-12-15).

F1  push payload carries a real system notification (APNS config + badge).
F2  DELETE /api/notifications/{id}/ removes the row for its owner.
F3/F4/F9 sales alerts are EMAILS to the roles configured in SiteConfig;
    the admin push path is gone — push is for the customer only.
F5/F6 editable email texts (EmailTemplate) fall back to the code defaults,
    and an edited template is what actually goes out.
F7  the booking confirmation email carries the CancellationPolicy terms.
"""

from unittest import mock

import pytest
from rest_framework import status

pytestmark = pytest.mark.django_db


@pytest.fixture
def user():
    from django.contrib.auth import get_user_model

    return get_user_model().objects.create_user(email="cliente@test.com", password="pass12345")


@pytest.fixture
def staff():
    """One active account per staff role, with a distinct mailbox."""

    def make(role):
        from django.contrib.auth import get_user_model

        return get_user_model().objects.create_user(
            email=f"{role}@test.com", password="pass12345", role=role
        )

    return {role: make(role) for role in ("superadmin", "dueno", "gerente", "recepcionista")}


@pytest.fixture
def api_auth_client(api_client, user):
    from rest_framework_simplejwt.tokens import RefreshToken

    token = RefreshToken.for_user(user)
    api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {token.access_token}")
    return api_client


def _confirm_data():
    return {
        "court": "Cancha 1",
        "date": "20/12/2026",
        "time": "20:00",
        "duration": 90,
        "booking_id": 1,
    }


def _alert_data():
    return {
        "user": "x@test.com",
        "court": "Cancha 1",
        "date": "20/12/2026",
        "time": "20:00",
        "duration": 90,
        "booking_id": 1,
    }


class TestDeleteNotifications:
    """F2 — the app can delete notifications and they vanish server-side."""

    def test_delete_returns_204_and_removes_the_row(self, api_auth_client, user):
        from apps.notifications.models import Notification
        from apps.notifications.services import NotificationService

        notification = NotificationService.notify(user, "booking_confirmed", "T", "B")
        resp = api_auth_client.delete(f"/api/notifications/{notification.id}/")
        assert resp.status_code == status.HTTP_204_NO_CONTENT
        assert not Notification.objects.filter(pk=notification.id).exists()

    def test_delete_refuses_a_foreign_notification(self, api_auth_client):
        from django.contrib.auth import get_user_model

        from apps.notifications.models import Notification

        other = get_user_model().objects.create_user(email="otro@test.com", password="pass12345")
        notification = Notification.objects.create(
            user=other, event_type="booking_confirmed", title="T", body="B"
        )
        resp = api_auth_client.delete(f"/api/notifications/{notification.id}/")
        assert resp.status_code == status.HTTP_404_NOT_FOUND
        assert Notification.objects.filter(pk=notification.id).exists()

    def test_list_items_carry_the_app_contract_fields(self, api_auth_client, user):
        from apps.notifications.services import NotificationService

        NotificationService.notify(user, "booking_confirmed", "T", "B")
        resp = api_auth_client.get("/api/notifications/")
        assert resp.status_code == status.HTTP_200_OK
        item = resp.data["results"][0]
        for field in ("id", "title", "body", "read", "created_at"):
            assert field in item, f"GET /api/notifications/ item is missing '{field}'"
        assert item["read"] is False

    def test_read_flag_flips_after_mark_read(self, api_auth_client, user):
        from apps.notifications.services import NotificationService

        notification = NotificationService.notify(user, "booking_confirmed", "T", "B")
        resp = api_auth_client.post(f"/api/notifications/{notification.id}/read/")
        assert resp.status_code == status.HTTP_200_OK
        assert resp.data["read"] is True


class TestEditableEmailTexts:
    """F5/F6 — the EmailTemplate row IS the email (NO SILENT FALLBACKS)."""

    def test_the_seed_ships_the_localized_defaults(self, user, mailoutbox):
        from apps.notifications.services import NotificationService

        # The migration-seeded row is the source of truth and carries the
        # built-in defaults as its initial values.
        NotificationService.notify(user, "booking_confirmed", data=_confirm_data())
        mail = mailoutbox[0]
        assert mail.subject == "Reserva confirmada"
        assert "Cancha 1" in mail.body

    def test_edited_template_is_the_email_that_goes_out(self, user, mailoutbox):
        from apps.notifications.models import EmailTemplate
        from apps.notifications.services import NotificationService

        EmailTemplate.objects.update_or_create(
            key="booking_confirmed",
            language="es",
            defaults={
                "subject": "Asunto editado",
                "body_text": "Cuerpo editado {court}",
                "body_html": "<p>HTML editado</p>",
            },
        )
        NotificationService.notify(user, "booking_confirmed", data=_confirm_data())
        assert len(mailoutbox) == 1
        mail = mailoutbox[0]
        assert mail.subject == "Asunto editado"
        assert "Cuerpo editado Cancha 1" in mail.body
        html = mail.alternatives[0][0]
        assert "HTML editado" in html

    def test_missing_row_fails_the_send_loudly(self, user, mailoutbox, caplog):
        from apps.notifications.models import EmailTemplate
        from apps.notifications.services import NotificationService

        EmailTemplate.objects.filter(key="booking_confirmed").delete()
        NotificationService.notify(user, "booking_confirmed", data=_confirm_data())
        assert len(mailoutbox) == 0, "no silent substitute may be sent"
        assert "EmailTemplate row missing" in caplog.text

    def test_missing_row_raises_a_clear_error(self):
        from apps.notifications.models import EmailTemplate, EmailTemplateError

        EmailTemplate.objects.filter(key="booking_confirmed").delete()
        with pytest.raises(EmailTemplateError, match="seed_email_templates"):
            EmailTemplate.load("booking_confirmed", "es")

    def test_broken_row_fails_the_send_loudly(self, user, mailoutbox, caplog):
        from apps.notifications.models import EmailTemplate
        from apps.notifications.services import NotificationService

        EmailTemplate.objects.filter(key="booking_confirmed", language="es").update(
            subject=""
        )
        NotificationService.notify(user, "booking_confirmed", data=_confirm_data())
        assert len(mailoutbox) == 0
        assert "empty subject" in caplog.text

    def test_unreadable_row_fails_the_send_loudly(self, user, mailoutbox, caplog):
        from django.db import DatabaseError

        from apps.notifications.models import EmailTemplateError
        from apps.notifications.services import NotificationService

        with mock.patch(
            "apps.notifications.models.EmailTemplate.objects.filter",
            side_effect=DatabaseError("table missing"),
        ):
            with pytest.raises(EmailTemplateError, match="unreadable"):
                NotificationService.compose_email(
                    "booking_confirmed", "es", "", "", _confirm_data()
                )
        assert "EmailTemplate unreadable" in caplog.text

    def test_unknown_placeholder_fails_the_send(self, user, mailoutbox):
        from apps.notifications.models import EmailTemplate, EmailTemplateError
        from apps.notifications.services import NotificationService

        EmailTemplate.objects.filter(key="booking_confirmed", language="es").update(
            body_text="Hola {inexistente}"
        )
        with pytest.raises(EmailTemplateError, match="inexistente"):
            NotificationService.compose_email(
                "booking_confirmed", "es", "", "", _confirm_data()
            )
        assert len(mailoutbox) == 0

    def test_english_template_applies_only_to_english(self, user, mailoutbox):
        from apps.notifications.models import EmailTemplate
        from apps.notifications.services import NotificationService

        EmailTemplate.objects.update_or_create(
            key="booking_confirmed",
            language="en",
            defaults={"subject": "Edited subject", "body_text": "Edited body {court}"},
        )
        NotificationService.notify(user, "booking_confirmed", data=_confirm_data())
        assert mailoutbox[0].subject == "Reserva confirmada"  # user speaks es

    def test_shell_texts_are_editable_too(self, user, mailoutbox):
        from apps.notifications.models import EmailTemplate
        from apps.notifications.services import NotificationService

        EmailTemplate.objects.update_or_create(
            key="shell_footer_note",
            language="es",
            defaults={"body_text": "Pie editado del club"},
        )
        EmailTemplate.objects.update_or_create(
            key="shell_club_name",
            language="es",
            defaults={"body_text": "Club Editado"},
        )
        NotificationService.notify(user, "booking_confirmed", data=_confirm_data())
        html = mailoutbox[0].alternatives[0][0]
        assert "Pie editado del club" in html
        assert "Club Editado" in html

    def test_seeding_is_idempotent_and_complete(self):
        from apps.notifications.models import EmailTemplate
        from apps.notifications.services import (
            MESSAGE_TEMPLATES,
            seed_email_templates,
        )

        # The migration seeded the rows; a second seed creates nothing new.
        assert seed_email_templates() == []
        expected = (len(MESSAGE_TEMPLATES) + len(EmailTemplate.SHELL_KEYS)) * 2
        assert EmailTemplate.objects.count() == expected


class TestSalesAlertsGoByEmail:
    """F3/F4/F9 — email to the configured roles, never push to admins."""

    def test_alert_goes_to_superadmin_and_dueno_by_default(self, staff, mailoutbox):
        from apps.notifications.services import NotificationService

        NotificationService.notify_admins("admin_booking_created", _alert_data())
        recipients = {addr for mail in mailoutbox for addr in mail.to}
        assert recipients == {"superadmin@test.com", "dueno@test.com"}

    def test_alert_respects_the_role_checkboxes(self, staff, mailoutbox):
        from apps.common.models import SiteConfig
        from apps.notifications.services import NotificationService

        config = SiteConfig.load()
        config.notify_sales_dueno = False
        config.notify_sales_gerente = True
        config.save()
        NotificationService.notify_admins("admin_booking_created", _alert_data())
        recipients = {addr for mail in mailoutbox for addr in mail.to}
        assert recipients == {"superadmin@test.com", "gerente@test.com"}

    def test_no_push_to_admins(self, staff, mailoutbox):
        from apps.notifications.services import NotificationService

        with mock.patch.object(NotificationService, "_send_push") as push:
            NotificationService.notify_admins("admin_booking_created", _alert_data())
        push.assert_not_called()
        assert mailoutbox, "the alert must still go out (by email)"

    def test_inapp_rows_stay_for_every_staff_account(self, staff, mailoutbox):
        from apps.notifications.models import Notification
        from apps.notifications.services import NotificationService

        NotificationService.notify_admins("admin_booking_created", _alert_data())
        # Audit trail for all staff; only the configured roles get the email.
        assert Notification.objects.filter(event_type="admin_booking_created").count() == 4

    def test_extra_alert_address_from_the_club_settings(self, staff, mailoutbox):
        from apps.courts.models import Venue
        from apps.notifications.services import NotificationService

        Venue.objects.create(name="V", booking_alert_email="extra@test.com")
        NotificationService.notify_admins("admin_booking_created", _alert_data())
        recipients = {addr for mail in mailoutbox for addr in mail.to}
        assert "extra@test.com" in recipients

    def test_alert_email_carries_the_edited_template(self, staff, mailoutbox):
        from apps.notifications.models import EmailTemplate
        from apps.notifications.services import NotificationService

        EmailTemplate.objects.filter(key="admin_booking_created", language="es").update(
            subject="AVISO editado"
        )
        NotificationService.notify_admins("admin_booking_created", _alert_data())
        assert all(mail.subject == "AVISO editado" for mail in mailoutbox)

    def test_smtp_failure_is_surfaced_never_silently_dropped(self, staff, mailoutbox, caplog):
        from apps.notifications import services as notifications_services
        from apps.notifications.services import NotificationService

        with mock.patch.object(
            notifications_services, "send_html_email", side_effect=OSError("smtp down")
        ):
            with pytest.raises(OSError):
                NotificationService.notify_admins(
                    "admin_booking_created", _alert_data()
                )
        assert "Failed to send admin booking alert email" in caplog.text

    def test_customer_push_stays(self, user, mailoutbox):
        from apps.notifications.services import NotificationService

        with mock.patch.object(NotificationService, "_send_push") as push:
            NotificationService.notify(user, "booking_confirmed", "T", "B")
        push.assert_called_once()


class TestPushPayload:
    """F1 — the FCM message must produce a system-level notification."""

    def test_message_carries_notification_and_apns_payload(self):
        from apps.notifications.services import NotificationService

        msg = NotificationService._build_push_message(
            ["tok-1"], "Titulo", "Cuerpo", {"booking_id": "7"}, badge=3
        )
        assert msg.notification.title == "Titulo"
        assert msg.notification.body == "Cuerpo"
        assert msg.tokens == ["tok-1"]
        assert msg.data == {"booking_id": "7"}

        aps = msg.apns.payload.aps
        assert aps.sound == "default"
        assert aps.badge == 3
        assert aps.category
        assert aps.content_available is True
        assert msg.apns.payload.custom_data == {"booking_id": "7"}
        assert msg.android.priority == "high"

    def test_data_only_fallback_when_there_is_no_text(self):
        from apps.notifications.services import NotificationService

        msg = NotificationService._build_push_message(["tok-1"], "", "", {"k": "v"})
        assert msg.notification is None
        assert msg.data == {"k": "v"}
        assert msg.apns.payload.aps.content_available is True

    def test_send_push_sets_the_unread_badge(self, user, mailoutbox):
        from apps.notifications.models import DeviceToken, Notification
        from apps.notifications.services import NotificationService

        DeviceToken.objects.create(user=user, platform="ios", token="tok-1")
        Notification.objects.create(
            user=user, event_type="x", title="T", body="B", data={}
        )
        with (
            mock.patch("firebase_admin._apps", new={"app": object()}),
            mock.patch("firebase_admin.messaging.send_each_for_multicast") as send,
        ):
            NotificationService._send_push(user, "Titulo", "Cuerpo", {})
        assert send.call_count == 1
        message = send.call_args[0][0]
        assert message.apns.payload.aps.badge == 1


class TestCancellationPolicyInConfirmation:
    """F7 — the confirmation email carries the active CancellationPolicy."""

    @staticmethod
    def _policy():
        from apps.courts.models import Venue
        from apps.policies.models import CancellationPolicy

        venue = Venue.objects.create(name="Andes Padel Club")
        return CancellationPolicy.objects.create(
            venue=venue, free_window_hours=24, penalty_ratio="0.50", no_show_ratio="1.00"
        )

    def test_confirmation_email_lists_the_policy_terms(self, user, mailoutbox):
        from apps.notifications.services import NotificationService

        self._policy()
        NotificationService.notify(user, "booking_confirmed", data=_confirm_data())
        mail = mailoutbox[0]
        assert "Condiciones de cancelación" in mail.body
        assert "24 horas" in mail.body
        assert "50%" in mail.body
        assert "100%" in mail.body
        assert "Condiciones de cancelación" in mail.alternatives[0][0]

    def test_policy_rides_the_edited_template_too(self, user, mailoutbox):
        from apps.notifications.models import EmailTemplate
        from apps.notifications.services import NotificationService

        self._policy()
        EmailTemplate.objects.filter(key="booking_confirmed", language="es").update(
            body_html="<p>Resumen editado</p>"
        )
        NotificationService.notify(user, "booking_confirmed", data=_confirm_data())
        mail = mailoutbox[0]
        assert "Resumen editado" in mail.alternatives[0][0]
        assert "Condiciones de cancelación" in mail.alternatives[0][0]
        assert "Condiciones de cancelación" in mail.body
