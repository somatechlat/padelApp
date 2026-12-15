from django.utils.translation import gettext_lazy as _
from rest_framework import serializers

from apps.events.models import (
    Category,
    ChangeRequest,
    Event,
    EventRegistration,
    NewsPost,
    OpenMatch,
    Tournament,
    TournamentRegistration,
)


class CategorySerializer(serializers.ModelSerializer):
    """Opciones del catalogo COMPARTIDO de categorias (torneos y ligas)."""

    class Meta:
        model = Category
        fields = ("id", "name", "order", "is_active")
        read_only_fields = ("id",)


# Compat: the catalog used to be tournament-only.
TournamentCategorySerializer = CategorySerializer


class EventSerializer(serializers.ModelSerializer):
    title_localized = serializers.CharField(read_only=True)
    description_localized = serializers.CharField(read_only=True)
    attendee_count = serializers.IntegerField(read_only=True)
    is_full = serializers.BooleanField(read_only=True)
    spots_left = serializers.IntegerField(read_only=True, allow_null=True)
    sold_out = serializers.BooleanField(read_only=True)
    joined = serializers.SerializerMethodField()
    image_url = serializers.SerializerMethodField()
    # `category` keeps meaning the event TYPE for the app; `event_type` is the
    # internal name exposed additively. Both write the same model field.
    category = serializers.CharField(source="event_type", required=False)
    event_type = serializers.CharField(required=False)
    categories = CategorySerializer(many=True, read_only=True)
    category_ids = serializers.PrimaryKeyRelatedField(
        many=True,
        queryset=Category.objects.all(),
        source="categories",
        write_only=True,
        required=False,
    )
    required_skill_level_name = serializers.CharField(
        source="required_skill_level.name", read_only=True, default=None, allow_null=True
    )

    class Meta:
        model = Event
        fields = (
            "id",
            "title",
            "title_es",
            "title_localized",
            "description",
            "description_es",
            "description_localized",
            "start_at",
            "end_at",
            "location",
            "category",
            "event_type",
            "status",
            "capacity",
            "allow_registration",
            "attendee_count",
            "is_full",
            "spots_left",
            "sold_out",
            "sold_out_since",
            "in_slider",
            "categories",
            "category_ids",
            "required_skill_level",
            "required_skill_level_name",
            "joined",
            "image",
            "image_url",
            "created_at",
        )
        read_only_fields = ("created_at", "sold_out_since")

    def get_joined(self, obj):
        request = self.context.get("request")
        if not request or not request.user.is_authenticated:
            return False
        return obj.registrations.filter(
            user=request.user, status=EventRegistration.Status.GOING
        ).exists()

    def get_image_url(self, obj):
        if not obj.image:
            return ""
        request = self.context.get("request")
        url = obj.image.url
        if request is not None:
            return request.build_absolute_uri(url)
        return url


class _CategoryIdField(serializers.PrimaryKeyRelatedField):
    """`category_id` accepting omitted/empty as "no category".

    The app sends nothing when the admin list is empty; an empty string from a
    plainer client must not 400 on setups where the field is optional anyway.
    """

    def to_internal_value(self, data):
        if data is None or data == "":
            return None
        return super().to_internal_value(data)


class EventJoinSerializer(serializers.Serializer):
    """Input of 'Me apunto': `category_id` (obligatoria si el evento tiene)."""

    category_id = _CategoryIdField(
        queryset=Category.objects.filter(is_active=True),
        source="category",
        required=False,
        allow_null=True,
    )


class NewsPostSerializer(serializers.ModelSerializer):
    title_localized = serializers.CharField(read_only=True)
    body_localized = serializers.CharField(read_only=True)
    image_url = serializers.SerializerMethodField()

    class Meta:
        model = NewsPost
        fields = (
            "id",
            "title",
            "title_es",
            "title_localized",
            "summary",
            "body",
            "body_es",
            "body_localized",
            "image",
            "image_url",
            "link_url",
            "in_slider",
            "status",
            "published_at",
            "created_at",
        )
        read_only_fields = ("published_at", "created_at")

    def get_image_url(self, obj):
        if not obj.image:
            return ""
        request = self.context.get("request")
        url = obj.image.url
        if request is not None:
            return request.build_absolute_uri(url)
        return url


class TournamentSerializer(serializers.ModelSerializer):
    name_localized = serializers.CharField(read_only=True)
    confirmed_count = serializers.IntegerField(read_only=True)
    spots_left = serializers.IntegerField(read_only=True)
    sold_out = serializers.BooleanField(read_only=True)
    image_url = serializers.SerializerMethodField()
    categories = CategorySerializer(many=True, read_only=True)
    required_skill_level_name = serializers.CharField(
        source="required_skill_level.name", read_only=True, default=None, allow_null=True
    )

    class Meta:
        model = Tournament
        fields = (
            "id",
            "name",
            "name_es",
            "name_localized",
            "description",
            "description_es",
            "start_date",
            "end_date",
            "capacity",
            "price",
            "price_per_person",
            "registration_deadline",
            "status",
            "confirmed_count",
            "spots_left",
            "sold_out",
            "sold_out_since",
            "in_slider",
            "image",
            "image_url",
            "categories",
            "required_skill_level",
            "required_skill_level_name",
            "created_at",
        )
        read_only_fields = ("created_at", "sold_out_since")

    def get_image_url(self, obj):
        if not obj.image:
            return ""
        request = self.context.get("request")
        url = obj.image.url
        if request is not None:
            return request.build_absolute_uri(url)
        return url


class TournamentRegistrationSerializer(serializers.ModelSerializer):
    category = CategorySerializer(read_only=True)
    category_id = _CategoryIdField(
        queryset=Category.objects.filter(is_active=True),
        source="category",
        write_only=True,
        required=False,
        allow_null=True,
    )

    class Meta:
        model = TournamentRegistration
        fields = (
            "id",
            "tournament",
            "partner_name",
            "category",
            "category_id",
            "status",
            "created_at",
        )
        read_only_fields = ("status", "created_at")


class OpenMatchSerializer(serializers.ModelSerializer):
    players_count = serializers.IntegerField(read_only=True)
    created_by_name = serializers.CharField(source="created_by.full_name", read_only=True)
    skill_level_name = serializers.CharField(
        source="skill_level.name", read_only=True, default=None
    )
    joined = serializers.SerializerMethodField()

    class Meta:
        model = OpenMatch
        fields = (
            "id",
            "created_by",
            "created_by_name",
            "skill_level",
            "skill_level_name",
            "date",
            "start_time",
            "duration_minutes",
            "max_players",
            "notes",
            "status",
            "players_count",
            "joined",
            "created_at",
        )
        read_only_fields = ("created_by", "status", "created_at")

    def get_joined(self, obj):
        request = self.context.get("request")
        if not request or not request.user.is_authenticated:
            return False
        return obj.players.filter(user=request.user).exists()


class ChangeRequestSerializer(serializers.ModelSerializer):
    """A3 — solicitud del usuario de cambio de nivel/categoria."""

    user_email = serializers.EmailField(source="user.email", read_only=True)
    requested_skill_level_name = serializers.CharField(
        source="requested_skill_level.name", read_only=True, default=None, allow_null=True
    )
    requested_category_name = serializers.CharField(
        source="requested_category.name", read_only=True, default=None, allow_null=True
    )

    class Meta:
        model = ChangeRequest
        fields = (
            "id",
            "user",
            "user_email",
            "requested_skill_level",
            "requested_skill_level_name",
            "requested_category",
            "requested_category_name",
            "reason",
            "status",
            "handled_by",
            "handled_at",
            "created_at",
        )
        read_only_fields = (
            "user",
            "status",
            "handled_by",
            "handled_at",
            "created_at",
        )

    def validate(self, attrs):
        if not attrs.get("requested_skill_level") and not attrs.get("requested_category"):
            raise serializers.ValidationError(
                _("Debes solicitar un cambio de nivel o de categoria")
            )
        return attrs
