from django.utils.translation import gettext as _
from rest_framework import serializers

from apps.bookings.config import booking_durations
from apps.bookings.models import CHANNEL_VALUES, Booking
from apps.bookings.services import BookingService, normalize_channel
from apps.pricing.services import PricingConfigurationError


class ChannelField(serializers.Field):
    """One flag ("whatsapp"), a CSV ("whatsapp,llamada") or a list of flags.

    WhatsApp and Llamada are checkboxes and a booking may carry both (C7);
    the dashboard counts each flag. Unknown flags are rejected loudly instead
    of being silently dropped.
    """

    default_error_messages = {
        "invalid": _("Canal invalido. Use: app, whatsapp, llamada, mostrador."),
    }

    def to_internal_value(self, data):
        if isinstance(data, str):
            parts = data.replace(";", ",").split(",")
        elif isinstance(data, (list, tuple, set)):
            parts = list(data)
        else:
            self.fail("invalid")
        flags = {str(part).strip().lower() for part in parts}
        if not flags:
            self.fail("invalid")
        unknown = flags - set(CHANNEL_VALUES)
        if unknown:
            self.fail("invalid")
        return normalize_channel(sorted(flags))

    def to_representation(self, value):
        return value


class GuestBookingSerializer(serializers.Serializer):
    """The counter's "CLIENTE NO REGISTRADO" fields (C6/C8).

    name >= 2 chars, phone required, a valid email. The email is what ties the
    booking to an account: existing one is reused (C6c), otherwise a
    lightweight guest account is created for it.
    """

    full_name = serializers.CharField(max_length=120)
    phone = serializers.CharField(
        max_length=40,
        error_messages={
            "blank": _("El telefono es obligatorio."),
            "required": _("El telefono es obligatorio."),
        },
    )
    email = serializers.EmailField()

    def validate_full_name(self, value):
        name = " ".join(value.split())
        if len(name) < 2:
            raise serializers.ValidationError(_("El nombre debe tener al menos 2 caracteres."))
        return name

    def validate_phone(self, value):
        phone = value.strip()
        if len(phone) < 5:
            raise serializers.ValidationError(_("El telefono es obligatorio."))
        return phone

    def validate_email(self, value):
        return value.strip().lower()


class BookingCreateSerializer(serializers.Serializer):
    court = serializers.IntegerField()
    date = serializers.DateField()
    start_time = serializers.TimeField()
    duration_minutes = serializers.IntegerField(min_value=30, max_value=240)
    # Optional so the published app (build 13), which never sends it, keeps
    # booking at the whole-court equivalent (4 shares) and the response says so
    # (`players_assumed`). API v-next makes this REQUIRED: new payloads without
    # a party size must be rejected there — compat stays until build 13 dies.
    players = serializers.IntegerField(min_value=1, max_value=8, required=False)
    # F8: the cancellation policy must be accepted; there is no booking
    # without it. The acceptance is stamped on the row.
    policy_accepted = serializers.BooleanField(
        required=True,
        error_messages={
            "required": _("Debe aceptar la politica de cancelacion para reservar."),
        },
    )
    channel = ChannelField(required=False)
    guest = GuestBookingSerializer(required=False)

    def validate_policy_accepted(self, value):
        if not value:
            raise serializers.ValidationError(
                _("Debe aceptar la politica de cancelacion para reservar.")
            )
        return value

    def validate_duration_minutes(self, value):
        """Only durations the admin configured may be sold (C11, no fallbacks).

        ``booking_durations()`` raises when SiteConfig is unreadable — that is
        a server error, not a validation error, and it stays one.
        """
        allowed = booking_durations()
        if value not in allowed:
            raise serializers.ValidationError(
                _(
                    "Duracion no configurada. Opciones: %(opciones)s "
                    "(Admin > Ajustes)."
                )
                % {"opciones": ", ".join(str(d) for d in allowed)}
            )
        return value

    def create(self, validated_data):
        from apps.courts.models import Court

        try:
            court = Court.objects.get(pk=validated_data["court"], status="active")
        except Court.DoesNotExist as err:
            raise serializers.ValidationError({"court": "Cancha no encontrada o inactiva"}) from err
        user = self.context["request"].user
        guest = validated_data.get("guest")
        if guest:
            # C6c: an existing account wins (and nothing on it is rewritten);
            # otherwise a guest client account is created for the address.
            user, _linked = BookingService.resolve_guest(
                guest["full_name"], guest["phone"], guest["email"]
            )
        try:
            return BookingService.hold(
                user,
                court,
                validated_data["date"],
                validated_data["start_time"],
                validated_data["duration_minutes"],
                validated_data.get("players", 4),
                channel=validated_data.get("channel") or "app",
                guest=guest,
                policy_accepted=validated_data["policy_accepted"],
            )
        except PricingConfigurationError as err:
            # No configured price for some segment: refuse the quote with the
            # explicit error instead of inventing a number (no silent fallbacks).
            raise serializers.ValidationError(str(err)) from err


class BookingPreviewSerializer(serializers.Serializer):
    court = serializers.IntegerField()
    date = serializers.DateField()
    start_time = serializers.TimeField()
    duration_minutes = serializers.IntegerField(min_value=30, max_value=240)
    players = serializers.IntegerField(min_value=1, max_value=8, required=False)
    price = serializers.DecimalField(max_digits=8, decimal_places=2, read_only=True)
    per_person = serializers.DecimalField(max_digits=8, decimal_places=2, read_only=True)

    def validate(self, attrs):
        from apps.courts.models import Court

        try:
            court = Court.objects.get(pk=attrs["court"], status="active")
        except Court.DoesNotExist as err:
            raise serializers.ValidationError({"court": "Cancha no encontrada o inactiva"}) from err
        players_given = "players" in attrs
        players = attrs.get("players", 4)
        # E1: the quote carries the 30-min segment breakdown and flags the
        # legacy 4-share default when the request had no party size, so the
        # response can say so instead of hiding it.
        try:
            quote = BookingService.quote(
                court,
                attrs["date"],
                attrs["start_time"],
                attrs["duration_minutes"],
                players,
                players_assumed=not players_given,
            )
        except PricingConfigurationError as err:
            # No configured price for some segment: refuse the quote with the
            # explicit error naming the segment (no silent fallbacks).
            raise serializers.ValidationError(str(err)) from err
        attrs["_quote"] = quote
        attrs["_price"] = quote["price"]
        attrs["_per_person"] = quote["per_person"]
        return attrs


class BookingSerializer(serializers.ModelSerializer):
    court = serializers.CharField(source="court.name", read_only=True)
    court_id = serializers.IntegerField(source="court.id", read_only=True)
    slots = serializers.SerializerMethodField()
    channel_display = serializers.CharField(read_only=True)
    display_name = serializers.CharField(read_only=True)

    class Meta:
        model = Booking
        fields = [
            "id",
            "user",
            "court",
            "court_id",
            "date",
            "start_time",
            "end_time",
            "duration_minutes",
            "players",
            "price",
            "price_breakdown",
            "status",
            "slots",
            "channel",
            "channel_display",
            "display_name",
            "policy_accepted",
            "policy_accepted_at",
            "guest_name",
            "guest_phone",
            "guest_email",
            "created_at",
        ]
        read_only_fields = fields

    def get_slots(self, obj):
        return [
            {"start": bs.slot.start.strftime("%H:%M"), "status": bs.slot.status}
            for bs in obj.slots.select_related("slot").all()
        ]
