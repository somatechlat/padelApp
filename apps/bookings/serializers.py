from decimal import Decimal

from rest_framework import serializers

from apps.bookings.models import Booking
from apps.bookings.services import BookingService


class BookingCreateSerializer(serializers.Serializer):
    court = serializers.IntegerField()
    date = serializers.DateField()
    start_time = serializers.TimeField()
    duration_minutes = serializers.IntegerField(min_value=30, max_value=240)
    # Optional so the published app (build 13), which never sends it, keeps
    # booking at the whole-court equivalent (4 shares). The new wizard always
    # sends the count explicitly, starting at 1.
    players = serializers.IntegerField(min_value=1, max_value=8, required=False)

    def create(self, validated_data):
        from apps.courts.models import Court

        try:
            court = Court.objects.get(pk=validated_data["court"], status="active")
        except Court.DoesNotExist as err:
            raise serializers.ValidationError({"court": "Cancha no encontrada o inactiva"}) from err
        user = self.context["request"].user
        return BookingService.hold(
            user,
            court,
            validated_data["date"],
            validated_data["start_time"],
            validated_data["duration_minutes"],
            validated_data.get("players", 4),
        )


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
        players = attrs.get("players", 4)
        total = BookingService.preview(
            court, attrs["date"], attrs["start_time"], attrs["duration_minutes"], players
        )
        attrs["_price"] = total
        attrs["_per_person"] = (total / players).quantize(Decimal("0.01"))
        return attrs


class BookingSerializer(serializers.ModelSerializer):
    court = serializers.CharField(source="court.name", read_only=True)
    court_id = serializers.IntegerField(source="court.id", read_only=True)
    slots = serializers.SerializerMethodField()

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
            "status",
            "slots",
            "created_at",
        ]
        read_only_fields = fields

    def get_slots(self, obj):
        return [
            {"start": bs.slot.start.strftime("%H:%M"), "status": bs.slot.status}
            for bs in obj.slots.select_related("slot").all()
        ]
