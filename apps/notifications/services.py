import logging
import os

from django.conf import settings
from django.utils import translation
from django.utils.translation import gettext, gettext_noop

from apps.notifications.models import (
    DeviceToken,
    EmailTemplate,
    EmailTemplateError,
    Notification,
    NotificationPreference,
)
from apps.users.emails import notification_email_html, send_html_email

TRANSACTIONAL_EVENTS = {
    "booking_confirmed",
    "booking_cancelled",
    "booking_reminder",
    "booking_modified",
    "no_show_penalty",
    "payment_success",
    "payment_cash_on_arrival",
    "payment_cash_collected",
    "payment_failed",
    "payment_refunded",
    "transfer_pending",
    "transfer_confirmed",
    "transfer_rejected",
    "password_reset",
    "tournament_reminder",
    "tournament_confirmed",
    "tournament_registered",
    "news_published",
    "event_published",
    "event_registered",
    "admin_booking_created",
    "admin_cash_booking",
    "open_match_created",
    "password_change",
    "account_suspended",
    "account_activated",
}
DEFAULT_CHANNELS = ("email", "push", "inapp")

# Events whose email carries the club's cancellation terms: the messages that
# confirm a reservation (client change request).
CLAUSE_EVENTS = {"booking_confirmed", "payment_cash_on_arrival"}

# Message templates keyed by event type. The msgid (English) is the canonical
# string; titles/bodies are localized with ``gettext`` using the user's
# ``language_code`` and then interpolated with the event ``data`` params.
MESSAGE_TEMPLATES = {
    "booking_confirmed": (
        gettext_noop("Booking confirmed"),
        gettext_noop("Your booking for {court} on {date} at {time} ({duration} min) is confirmed."),
    ),
    "booking_cancelled": (
        gettext_noop("Booking cancelled"),
        gettext_noop("Your booking for {court} on {date} at {time} was cancelled."),
    ),
    "booking_reminder": (
        gettext_noop("Booking reminder"),
        gettext_noop("Reminder: {court} tomorrow at {time}."),
    ),
    "booking_reminder_2h": (
        gettext_noop("Booking starting soon"),
        gettext_noop("Your booking for {court} starts in 2 hours at {time}."),
    ),
    "booking_modified": (
        gettext_noop("Booking modified"),
        gettext_noop("Your booking for {court} has been rescheduled to {date} at {time}."),
    ),
    "no_show_penalty": (
        gettext_noop("No-show penalty"),
        gettext_noop(
            "You did not attend your booking for {court}. A penalty of {amount} has been applied."
        ),
    ),
    "payment_success": (
        gettext_noop("Payment received"),
        gettext_noop("We received your payment of {amount}."),
    ),
    # "Pago en el establecimiento": the money has NOT changed hands yet. The
    # booking is confirmed and the player pays cash at the court, where staff
    # marks it collected. Sending payment_success here told people their money
    # had been received when it had not.
    "payment_cash_on_arrival": (
        gettext_noop("Pay at the venue"),
        gettext_noop(
            "Your booking for {court} on {date} at {time} ({duration} min) is confirmed. "
            "You chose to pay {amount} at the club — pay at the counter and "
            "staff will mark your reservation as paid."
        ),
    ),
    "payment_cash_collected": (
        gettext_noop("Payment received"),
        gettext_noop("We received your cash payment of {amount} at the club. Thank you!"),
    ),
    "payment_failed": (
        gettext_noop("Payment failed"),
        gettext_noop(
            "Your payment of {amount} could not be processed. Please try again or contact support."
        ),
    ),
    "payment_refunded": (
        gettext_noop("Payment refunded"),
        gettext_noop("A refund of {amount} was processed."),
    ),
    "transfer_pending": (
        gettext_noop("Reservation pending payment confirmation"),
        gettext_noop(
            "Your booking has been received. We are reviewing your transfer "
            "receipt — you will get a confirmation once it is approved. "
            "Amount: {amount}."
        ),
    ),
    "transfer_confirmed": (
        gettext_noop("Transfer confirmed"),
        gettext_noop("Your bank transfer of {amount} was confirmed."),
    ),
    "transfer_rejected": (
        gettext_noop("Transfer rejected"),
        gettext_noop("Your bank transfer of {amount} was rejected. Reason: {reason}"),
    ),
    "tournament_reminder": (
        gettext_noop("Tournament reminder"),
        gettext_noop("The tournament {tournament} starts tomorrow."),
    ),
    "tournament_confirmed": (
        gettext_noop("Tournament registration confirmed"),
        gettext_noop("You are registered for {tournament}."),
    ),
    "tournament_registered": (
        gettext_noop("Tournament registration"),
        gettext_noop("Your registration for {tournament} has been received."),
    ),
    "news_published": (
        gettext_noop("New announcement"),
        gettext_noop("{title}"),
    ),
    "event_published": (
        gettext_noop("New event"),
        gettext_noop("{title}"),
    ),
    "event_registered": (
        gettext_noop("Inscripcion confirmada"),
        gettext_noop("Te apuntaste a: {title}"),
    ),
    "admin_booking_created": (
        gettext_noop("Nueva reserva"),
        gettext_noop("Nueva reserva de {user}: {court} el {date} a las {time} ({duration} min)."),
    ),
    "admin_booking_cancelled": (
        gettext_noop("Reserva cancelada"),
        gettext_noop(
            "Reserva de {user} cancelada: {court} el {date} a las {time} (#{booking_id})."
        ),
    ),
    "admin_cash_booking": (
        gettext_noop("Reserva pago en el establecimiento"),
        gettext_noop(
            "{user} reservó {court} el {date} a las {time} y pagará en el establecimiento."
        ),
    ),
    "admin_payment_confirmed": (
        gettext_noop("Pago recibido"),
        gettext_noop("Pago de {amount} ({method}) de {user}: {court} el {date} a las {time}."),
    ),
    "open_match_created": (
        gettext_noop("Nuevo partido en tu categoría"),
        gettext_noop("{title}"),
    ),
    "password_change": (
        gettext_noop("Password changed"),
        gettext_noop(
            "Your password was changed. If this was not you, contact support immediately."
        ),
    ),
    "account_suspended": (
        gettext_noop("Account suspended"),
        gettext_noop("Your account has been suspended. Contact the club for more information."),
    ),
    "account_activated": (
        gettext_noop("Account activated"),
        gettext_noop("Your account has been activated. You can now log in and book courts."),
    ),
}


class NotificationService:
    @staticmethod
    def channels_for(user, event_type):
        channels = set(DEFAULT_CHANNELS)
        prefs = NotificationPreference.objects.filter(user=user, event_type=event_type)
        for pref in prefs:
            if not pref.enabled:
                channels.discard(pref.channel)
        if event_type in TRANSACTIONAL_EVENTS:
            # Transactional notifications cannot be fully silenced.
            channels.add("inapp")
            channels.add("email")
        return channels

    @staticmethod
    def _localize(user, event_type, data):
        template = MESSAGE_TEMPLATES.get(event_type)
        if not template:
            return "", ""
        lang = getattr(user, "language_code", None) or "es"
        with translation.override(lang):
            title = gettext(template[0])
            body = gettext(template[1])
            try:
                body = body.format(**data)
            except (KeyError, IndexError) as e:
                logging.getLogger(__name__).warning(
                    "Notification template format error for %s: %s", event_type, e
                )
        return title, body

    @staticmethod
    def _cancellation_clauses(user, event_type):
        """Cancellation terms for the emails that confirm a reservation.

        Localized with the same language the notification body used.
        """
        if event_type not in CLAUSE_EVENTS:
            return None
        from apps.policies.services import PolicyService

        lang = getattr(user, "language_code", None) or "es"
        with translation.override(lang):
            return PolicyService.cancellation_clauses()

    @staticmethod
    def _fill(template, data, key=""):
        """Interpolate ``{placeholders}`` in an admin-edited template.

        A template referencing a parameter the event does not carry is a
        broken template: the send fails with a clear error and a log line
        (operator rule: NO SILENT FALLBACKS) instead of mailing half-formatted
        text.
        """
        if not template:
            return ""
        try:
            return template.format(**data)
        except (KeyError, IndexError) as err:
            logging.getLogger(__name__).error(
                "Email template '%s' references missing data: %s", key, err
            )
            raise EmailTemplateError(
                f"Email template '{key}' references missing data: {err}"
            ) from err

    @staticmethod
    def compose_email(event_type, language, title, body, data=None, clauses=None):
        """(subject, text_body, html_body) built from the EmailTemplate row.

        F5/F6 with NO SILENT FALLBACKS: the ``EmailTemplate`` row for
        ``(event, language)`` IS the content of the email — the code defaults
        are the seed only. A missing, unreadable or broken row (or a template
        whose placeholders the event data cannot fill) raises
        ``EmailTemplateError`` and the send fails with a log line instead of
        quietly mailing built-in text. ``title``/``body`` stay on the signature
        for the notify call sites but never replace the row's texts.

        The branded shell (logo, footer) always wraps the result, and the
        cancellation clauses (F7) are appended to both parts as before.
        """
        data = data or {}
        lang = (language or "es")[:2]
        template = EmailTemplate.load(event_type, lang)  # raises when missing/broken
        subject = NotificationService._fill(template.subject, data, event_type)
        text_body = NotificationService._fill(template.body_text, data, event_type)
        html_text = text_body
        custom_html = None
        if template.body_html.strip():
            custom_html = NotificationService._fill(template.body_html, data, event_type)
        if clauses and clauses[1]:
            # Email only: the in-app notice and the push stay short.
            text_body = (
                f"{text_body}\n\n{clauses[0]}\n" + "\n".join(f"- {line}" for line in clauses[1])
            )
        html_body = notification_email_html(
            subject, html_text, clauses=clauses, custom_html=custom_html, lang=lang
        )
        return subject, text_body, html_body

    @staticmethod
    def notify(user, event_type, title="", body="", data=None):
        data = data or {}
        if not title and not body:
            title, body = NotificationService._localize(user, event_type, data)
        Notification.objects.create(
            user=user, event_type=event_type, title=title, body=body, data=data
        )
        channels = NotificationService.channels_for(user, event_type)
        if "email" in channels:
            try:
                clauses = NotificationService._cancellation_clauses(user, event_type)
                lang = getattr(user, "language_code", None) or "es"
                subject, text_body, html_body = NotificationService.compose_email(
                    event_type, lang, title, body, data, clauses=clauses
                )
                send_html_email(
                    subject,
                    text_body,
                    html_body,
                    user.email,
                    from_addr=settings.DEFAULT_FROM_EMAIL,
                )
            except Exception:
                logging.getLogger(__name__).exception(
                    "Failed to send email notification to %s for event %s",
                    user.email,
                    event_type,
                )
        if "push" in channels:
            NotificationService._send_push(user, title, body, data)
        return Notification.objects.filter(user=user, event_type=event_type).latest("created_at")

    @staticmethod
    def _build_push_message(tokens, title, body, data=None, badge=0):
        """FCM multicast message that shows as a real system notification.

        F1: ``notification=`` carries the title/body so Android and iOS draw a
        system banner; the APNS payload adds sound, badge, category and
        content-available so iOS presents it at system level (not only inside
        the app) and wakes the app in background to sync the in-app list. With
        no title and no body the message goes data-only — the background
        fallback that still reaches the device without a banner.
        """
        from firebase_admin import messaging

        data_str = {str(k): str(v) for k, v in (data or {}).items()}
        has_text = bool((title or "").strip() or (body or "").strip())
        notification = messaging.Notification(title=title, body=body) if has_text else None
        # APNSPayload takes the custom fields as top-level kwargs (the aps dict
        # reserves its own key), which is exactly how the app reads them from
        # the APNS payload.
        custom_fields = {k: v for k, v in data_str.items() if k != "aps"}
        apns_payload = messaging.APNSPayload(
            aps=messaging.Aps(
                sound="default",
                badge=int(badge or 0),
                category="GENERAL",
                content_available=True,
            ),
            **custom_fields,
        )
        android_config = messaging.AndroidConfig(
            priority="high",
            notification=messaging.AndroidNotification(sound="default")
            if has_text
            else None,
        )
        return messaging.MulticastMessage(
            notification=notification,
            data=data_str or None,
            apns=messaging.APNSConfig(payload=apns_payload),
            android=android_config,
            tokens=list(tokens),
        )

    @staticmethod
    def _send_push(user, title, body, data):
        tokens = list(
            DeviceToken.objects.filter(user=user, is_active=True).values_list("token", flat=True)
        )
        if not tokens:
            return
        try:
            import firebase_admin
            from firebase_admin import credentials, messaging

            if not firebase_admin._apps:
                path = getattr(settings, "FIREBASE_CREDENTIALS_PATH", "")
                if not path or not os.path.exists(path):
                    return
                firebase_admin.initialize_app(credentials.Certificate(path))
            badge = Notification.objects.filter(user=user, read_at__isnull=True).count()
            message = NotificationService._build_push_message(
                tokens, title, body, data, badge=badge
            )
            messaging.send_each_for_multicast(message)
        except Exception:
            logging.getLogger(__name__).exception(
                "Failed to send push notification to user %s",
                user.id,
            )

    @staticmethod
    def notify_admins(event_type, data=None, title="", body=""):
        """Email the club staff about every confirmed sale/reservation (F3/F4/F9).

        Admins have no app, so the alert is an EMAIL — push to admins was
        removed (F4) and push is for the customer's app only. Recipients are
        the roles ticked in Admin > Ajustes (SiteConfig, superadmin + dueno by
        default), plus the extra alert address configured there. An in-app
        Notification row is still recorded for every staff account as an
        audit trail of the alert.
        """
        from django.contrib.auth import get_user_model

        from apps.common.services import site_config
        from apps.courts.models import Venue

        data = data or {}
        if not title and not body:
            # Localize with Spanish (club ops language) so admins always read
            # the alert in the club default.
            title, body = NotificationService._localize(
                type("U", (), {"language_code": "es"})(), event_type, data
            )

        User = get_user_model()
        admins = User.objects.filter(
            role__in=("recepcionista", "gerente", "dueno", "superadmin"),
            is_active=True,
        )
        for admin in admins:
            Notification.objects.create(
                user=admin, event_type=event_type, title=title, body=body, data=data
            )

        config = site_config()
        recipients = [
            admin.email for admin in admins if admin.email and admin.role in config.sales_alert_roles
        ]
        venue = Venue.objects.first()
        if venue and venue.booking_alert_email:
            recipients.append(venue.booking_alert_email)

        failures = []
        for address in sorted(set(recipients)):
            try:
                subject, text_body, html_body = NotificationService.compose_email(
                    event_type, "es", title, body, data
                )
                send_html_email(
                    subject,
                    text_body,
                    html_body,
                    address,
                    from_addr=settings.DEFAULT_FROM_EMAIL,
                )
            except Exception as exc:
                logging.getLogger(__name__).exception(
                    "Failed to send admin booking alert email to %s",
                    address,
                )
                failures.append(exc)
        if failures:
            # The alert IS the email (admins have no app): never drop it
            # silently. The failure is re-raised so the Celery task retries and
            # the error surfaces to the worker / monitoring.
            raise failures[0]


def seed_email_templates(keys=None):
    """Create the initial ``EmailTemplate`` rows from the code defaults.

    Operator rule (NO SILENT FALLBACKS): the code defaults are the seed only —
    every ``(key, language)`` pair needs a row before its email can be sent.
    Only missing rows are created; admin edits are never overwritten. ``keys``
    limits the seeding to some keys (the Admin > Ajustes "restaurar" action).
    Returns the ``(key, language)`` pairs created.
    """
    from apps.users.emails import (
        CLUB_CITY,
        DEFAULT_FOOTER_NOTE,
        NOTIFICATION_FOOTER_NOTE,
        club_hours_text,
    )

    shell_defaults = {
        "shell_club_name": "Andes Pádel Club",
        "shell_tagline": f"Club de pádel · {CLUB_CITY} · {club_hours_text()}",
        "shell_footer_note": NOTIFICATION_FOOTER_NOTE,
        "shell_footer_note_auth": DEFAULT_FOOTER_NOTE,
    }
    known = set(MESSAGE_TEMPLATES) | set(EmailTemplate.SHELL_KEYS)
    wanted = [key for key in (keys or sorted(known)) if key in known]

    created = []
    for lang, _label in settings.LANGUAGES:
        for key in wanted:
            if key in shell_defaults:
                subject, body_text = "", shell_defaults[key]
            else:
                # The localized defaults with the raw {placeholders}, exactly
                # what Admin > Ajustes shows for a fresh row.
                with translation.override(lang):
                    subject = gettext(MESSAGE_TEMPLATES[key][0])
                    body_text = gettext(MESSAGE_TEMPLATES[key][1])
            _row, was_created = EmailTemplate.objects.get_or_create(
                key=key,
                language=lang,
                defaults={"subject": subject, "body_text": body_text},
            )
            if was_created:
                created.append((key, lang))
    return created
