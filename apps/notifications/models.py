import logging

from django.conf import settings
from django.db import DatabaseError, models


class Notification(models.Model):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="notifications"
    )
    event_type = models.CharField(max_length=50)
    title = models.CharField(max_length=200)
    body = models.TextField(blank=True)
    data = models.JSONField(default=dict, blank=True)
    read_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "notificacion"
        verbose_name_plural = "notificaciones"
        ordering = ("-created_at",)

    def mark_read(self):
        from django.utils import timezone

        self.read_at = timezone.now()
        self.save(update_fields=["read_at"])

    @property
    def is_read(self):
        """Boolean read flag for the app (the API exposes it as ``read``)."""
        return self.read_at is not None

    def __str__(self):
        return f"{self.user} - {self.title}"


class EmailTemplateError(Exception):
    """A template row is missing, unreadable or broken.

    Raised instead of silently substituting a hardcoded body (operator rule:
    NO SILENT FALLBACKS). The code defaults are the seed only; once rows
    exist they are the source of truth.
    """


class EmailTemplate(models.Model):
    """Admin-editable texts of one email (F5/F6) — the source of truth.

    ``key`` is an event type (``booking_confirmed``, ``admin_booking_created``,
    …) or one of the branded-shell keys (``shell_club_name``, ``shell_tagline``,
    ``shell_footer_note`` for notification mails, ``shell_footer_note_auth``
    for the account mails). ``language`` is ``es``/``en``.

    The rows are seeded from the code defaults by ``seed_email_templates``;
    afterwards the rows ARE the content of every email. For the ``shell_*``
    keys only ``body_text`` is used.
    """

    SHELL_KEYS = (
        "shell_club_name",
        "shell_tagline",
        "shell_footer_note",
        "shell_footer_note_auth",
    )

    key = models.CharField(max_length=64)
    language = models.CharField(max_length=8, default="es")
    subject = models.CharField(max_length=200, blank=True, default="")
    body_html = models.TextField(
        blank=True,
        default="",
        help_text="HTML opcional del cuerpo; se inserta dentro del diseno de marca",
    )
    body_text = models.TextField(blank=True, default="")
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "plantilla de correo"
        verbose_name_plural = "plantillas de correo"
        constraints = [
            models.UniqueConstraint(
                fields=("key", "language"), name="uniq_email_template_key_lang"
            )
        ]

    def __str__(self):
        return f"{self.key} [{self.language}]"

    @classmethod
    def load(cls, key: str, language: str) -> "EmailTemplate":
        """The authoritative row for ``(key, language)`` — no silent fallbacks.

        A missing, unreadable or broken row fails the send with a clear
        ``EmailTemplateError`` (and a log line) instead of quietly sending the
        built-in text. The built-ins are the SEED only: run ``manage.py
        seed_email_templates`` (or use Admin > Ajustes) to create rows.
        """
        lang = (language or "es")[:2]
        logger = logging.getLogger(__name__)
        try:
            template = cls.objects.filter(key=key, language=lang).first()
        except DatabaseError as err:
            logger.error("EmailTemplate unreadable for %s [%s]: %s", key, lang, err)
            raise EmailTemplateError(
                f"EmailTemplate is unreadable for '{key}' [{lang}]: {err}"
            ) from err
        if template is None:
            logger.error("EmailTemplate row missing for %s [%s]", key, lang)
            raise EmailTemplateError(
                f"EmailTemplate row missing for '{key}' [{lang}]. "
                "Run 'manage.py seed_email_templates' or create the row in Admin > Ajustes."
            )
        if not template.body_text.strip():
            logger.error("EmailTemplate %s [%s] has an empty body_text", key, lang)
            raise EmailTemplateError(
                f"EmailTemplate '{key}' [{lang}] has an empty body_text (broken row)."
            )
        if key not in cls.SHELL_KEYS and not template.subject.strip():
            logger.error("EmailTemplate %s [%s] has an empty subject", key, lang)
            raise EmailTemplateError(
                f"EmailTemplate '{key}' [{lang}] has an empty subject (broken row)."
            )
        return template


class NotificationPreference(models.Model):
    class Channel(models.TextChoices):
        EMAIL = "email", "Email"
        PUSH = "push", "Push"
        INAPP = "inapp", "En la app"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="notification_prefs"
    )
    event_type = models.CharField(max_length=50)
    channel = models.CharField(max_length=8, choices=Channel.choices)
    enabled = models.BooleanField(default=True)

    class Meta:
        verbose_name = "preferencia de notificacion"
        verbose_name_plural = "preferencias de notificacion"
        constraints = [
            models.UniqueConstraint(
                fields=("user", "event_type", "channel"), name="uniq_user_event_channel"
            )
        ]

    def __str__(self):
        return f"{self.user} - {self.event_type}/{self.channel}: {self.enabled}"


class DeviceToken(models.Model):
    class Platform(models.TextChoices):
        ANDROID = "android", "Android"
        IOS = "ios", "iOS"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="device_tokens"
    )
    platform = models.CharField(max_length=8, choices=Platform.choices)
    token = models.CharField(max_length=512, unique=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "token de dispositivo"
        verbose_name_plural = "tokens de dispositivo"

    def __str__(self):
        return f"{self.user} [{self.platform}]"
