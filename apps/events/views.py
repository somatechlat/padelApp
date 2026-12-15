from django.db.models import Q
from django.utils import timezone
from django.utils.translation import gettext_lazy as _
from rest_framework import generics, status, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.events.models import (
    Category,
    ChangeRequest,
    Event,
    NewsPost,
    OpenMatch,
    OpenMatchPlayer,
    Tournament,
    TournamentRegistration,
)
from apps.events.serializers import (
    CategorySerializer,
    ChangeRequestSerializer,
    EventJoinSerializer,
    EventSerializer,
    NewsPostSerializer,
    OpenMatchSerializer,
    TournamentRegistrationSerializer,
    TournamentSerializer,
)
from apps.events.services import (
    CategoryError,
    ChangeRequestService,
    EventService,
    FeedService,
    FullError,
    LevelMismatchError,
    NotOpenError,
    OpenMatchService,
    TournamentService,
)
from apps.users.permissions import IsStaffRole

STAFF_ROLES = ("recepcionista", "gerente", "dueno", "superadmin")


class CategoryListView(generics.ListAPIView):
    """Public combo-box options for the shared category catalog (A1)."""

    serializer_class = CategorySerializer
    permission_classes: list = []

    def get_queryset(self):
        return Category.objects.filter(is_active=True)


# Compat: the catalog endpoint used to be tournament-scoped.
TournamentCategoryListView = CategoryListView


class FeedView(APIView):
    """`GET /api/feed/` — slider unico del home (B3). Publico."""

    permission_classes: list = []
    authentication_classes: list = []

    def get(self, request):
        return Response(FeedService.slider_items(request))


class EventViewSet(viewsets.ModelViewSet):
    serializer_class = EventSerializer
    http_method_names = ["get", "post", "put", "patch", "delete"]

    def get_queryset(self):
        qs = Event.objects.prefetch_related("registrations", "categories").select_related(
            "required_skill_level"
        )
        if not self.request.user or not self.request.user.is_authenticated:
            return qs.none()
        if self.request.user.role not in STAFF_ROLES:
            qs = Event.published.all()
        # The app filters the home feed with `?category=quedada` — that is the
        # event TYPE (renamed `event_type` internally); both names work.
        category = self.request.query_params.get("category") or self.request.query_params.get(
            "event_type"
        )
        if category:
            qs = qs.filter(event_type=category)
        return qs

    def get_permissions(self):
        if self.action in ("create", "update", "partial_update", "destroy"):
            return (IsStaffRole(),)
        return (IsAuthenticated(),)

    def get_serializer_context(self):
        ctx = super().get_serializer_context()
        ctx["request"] = self.request
        return ctx

    def perform_create(self, serializer):
        serializer.save(created_by=self.request.user)

    @action(detail=True, methods=["post"])
    def join(self, request, pk=None):
        """RSVP 'Me apunto' — EventRegistration row, visible in admin."""
        event = self.get_object()
        input_ser = EventJoinSerializer(data=request.data)
        input_ser.is_valid(raise_exception=True)
        try:
            EventService.register(
                request.user, event, category=input_ser.validated_data.get("category")
            )
        except LevelMismatchError as exc:
            return Response(
                {"code": LevelMismatchError.code, "detail": str(exc)},
                status=status.HTTP_403_FORBIDDEN,
            )
        except CategoryError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        except NotOpenError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        except FullError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_409_CONFLICT)
        return Response(self.get_serializer(event).data)

    @action(detail=True, methods=["post"])
    def leave(self, request, pk=None):
        """Cancel RSVP 'No voy'."""
        event = self.get_object()
        EventService.leave(request.user, event)
        return Response(self.get_serializer(event).data)


class TournamentViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = TournamentSerializer

    def get_queryset(self):
        qs = Tournament.objects.prefetch_related("categories").select_related(
            "required_skill_level"
        )
        if not self.request.user or not self.request.user.is_authenticated:
            return qs.none()
        if self.request.user.role in STAFF_ROLES:
            return qs
        return qs.filter(status__in=(Tournament.Status.OPEN, Tournament.Status.IN_PROGRESS))

    def get_permissions(self):
        return (IsAuthenticated(),)

    def get_serializer_context(self):
        ctx = super().get_serializer_context()
        ctx["request"] = self.request
        return ctx

    @action(detail=True, methods=["post"])
    def register(self, request, pk=None):
        tournament = self.get_object()
        tournament.close_if_deadline_passed()
        # Serializers validate shape (partner_name, category_id must resolve to
        # an active category); the service enforces the business rule that a
        # category is required once any active category exists.
        input_ser = TournamentRegistrationSerializer(data=request.data, partial=True)
        input_ser.is_valid(raise_exception=True)
        try:
            reg = TournamentService.register(
                request.user,
                tournament,
                partner_name=input_ser.validated_data.get("partner_name", ""),
                category=input_ser.validated_data.get("category"),
            )
        except LevelMismatchError as exc:
            return Response(
                {"code": LevelMismatchError.code, "detail": str(exc)},
                status=status.HTTP_403_FORBIDDEN,
            )
        except CategoryError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        except ValueError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_409_CONFLICT)
        return Response(TournamentRegistrationSerializer(reg).data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=["post"])
    def confirm(self, request, pk=None):
        tournament = self.get_object()
        try:
            reg = TournamentRegistration.objects.get(tournament=tournament, user=request.user)
            TournamentService.confirm(reg)
        except TournamentRegistration.DoesNotExist:
            return Response(
                {"detail": _("Inscripcion no encontrada")}, status=status.HTTP_404_NOT_FOUND
            )
        return Response(TournamentRegistrationSerializer(reg).data)


class OpenMatchViewSet(viewsets.ModelViewSet):
    """Armar partidos: clients create open matches and join them."""

    serializer_class = OpenMatchSerializer
    http_method_names = ["get", "post", "delete"]

    def get_queryset(self):
        qs = OpenMatch.objects.select_related("created_by", "skill_level").prefetch_related(
            "players"
        )
        if not self.request.user or not self.request.user.is_authenticated:
            return qs.none()
        category = self.request.query_params.get("skill_level")
        if category:
            qs = qs.filter(skill_level_id=category)
        mine = self.request.query_params.get("mine")
        if mine in ("1", "true"):
            qs = qs.filter(players__user=self.request.user)
        return qs

    def get_permissions(self):
        return (IsAuthenticated(),)

    def perform_create(self, serializer):
        match = serializer.save(created_by=self.request.user)
        OpenMatchPlayer.objects.get_or_create(match=match, user=self.request.user)
        OpenMatchService.notify_category(match)

    def perform_destroy(self, instance):
        instance.status = instance.Status.CANCELLED
        instance.save(update_fields=["status"])

    @action(detail=True, methods=["post"])
    def join(self, request, pk=None):
        match = self.get_object()
        if match.status != OpenMatch.Status.OPEN:
            return Response(
                {"detail": _("El partido ya no esta abierto")},
                status=status.HTTP_409_CONFLICT,
            )
        if match.players.count() >= match.max_players:
            match.status = OpenMatch.Status.FULL
            match.save(update_fields=["status"])
            return Response(
                {"detail": _("El partido ya esta completo")},
                status=status.HTTP_409_CONFLICT,
            )
        _player, created = OpenMatchPlayer.objects.get_or_create(match=match, user=request.user)
        if not created:
            return Response(
                {"detail": _("Ya estas en este partido")},
                status=status.HTTP_409_CONFLICT,
            )
        if match.players.count() >= match.max_players:
            match.status = OpenMatch.Status.FULL
            match.save(update_fields=["status"])
        serializer = self.get_serializer(match)
        return Response(serializer.data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=["post"])
    def leave(self, request, pk=None):
        match = self.get_object()
        OpenMatchPlayer.objects.filter(match=match, user=request.user).delete()
        if match.status == OpenMatch.Status.FULL and match.players.count() < match.max_players:
            match.status = OpenMatch.Status.OPEN
            match.save(update_fields=["status"])
        return Response(self.get_serializer(match).data)


class NewsPostViewSet(viewsets.ModelViewSet):
    serializer_class = NewsPostSerializer
    http_method_names = ["get", "post", "put", "patch", "delete"]

    def get_queryset(self):
        qs = NewsPost.objects.all()
        if not self.request.user or not self.request.user.is_authenticated:
            return qs.none()
        if self.request.user.role in STAFF_ROLES:
            return qs
        # Publicadas y con la hora de publicacion alcanzada (las programadas
        # aparecen solas cuando les toca).
        return qs.filter(status=NewsPost.Status.PUBLISHED).filter(
            Q(published_at__isnull=True) | Q(published_at__lte=timezone.now())
        )

    def get_permissions(self):
        if self.action in ("create", "update", "partial_update", "destroy"):
            return (IsStaffRole(),)
        return (IsAuthenticated(),)

    def get_serializer_context(self):
        ctx = super().get_serializer_context()
        ctx["request"] = self.request
        return ctx

    def perform_create(self, serializer):
        serializer.save(created_by=self.request.user)


class ChangeRequestViewSet(viewsets.ViewSet):
    """A3 — el usuario solicita cambio de nivel/categoria con una razon."""

    http_method_names = ["get", "post"]

    def get_permissions(self):
        return (IsAuthenticated(),)

    def list(self, request):
        qs = ChangeRequest.objects.filter(user=request.user).select_related(
            "requested_skill_level", "requested_category", "handled_by"
        )
        return Response(ChangeRequestSerializer(qs, many=True).data)

    def create(self, request):
        serializer = ChangeRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        change_request = ChangeRequestService.submit(
            request.user,
            serializer.validated_data["reason"],
            requested_skill_level=serializer.validated_data.get("requested_skill_level"),
            requested_category=serializer.validated_data.get("requested_category"),
        )
        return Response(
            ChangeRequestSerializer(change_request).data, status=status.HTTP_201_CREATED
        )
