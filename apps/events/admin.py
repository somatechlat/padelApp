from django.contrib import admin

from apps.adminpanel.admin_base import RoleGatedAdmin
from apps.events.models import (
    Category,
    ChangeRequest,
    Event,
    EventRegistration,
    NewsPost,
    Tournament,
    TournamentRegistration,
)


@admin.register(Event)
class EventAdmin(RoleGatedAdmin):
    list_display = (
        "title_localized",
        "event_type",
        "status",
        "start_at",
        "end_at",
        "location",
        "capacity",
        "attendee_count",
        "allow_registration",
        "in_slider",
    )
    list_filter = ("status", "event_type", "allow_registration", "in_slider")
    search_fields = ("title", "title_es")
    readonly_fields = ("attendee_count", "sold_out_since")
    filter_horizontal = ("categories",)


@admin.register(EventRegistration)
class EventRegistrationAdmin(RoleGatedAdmin):
    list_display = ("event", "user", "category", "status", "created_at")
    list_filter = ("status", "event")
    search_fields = ("user__email", "event__title", "event__title_es")

    def has_add_permission(self, request):
        return False


@admin.register(Tournament)
class TournamentAdmin(RoleGatedAdmin):
    list_display = (
        "name_localized",
        "status",
        "start_date",
        "end_date",
        "capacity",
        "confirmed_count",
        "price",
        "price_per_person",
        "registration_deadline",
        "in_slider",
    )
    list_filter = ("status", "in_slider")
    search_fields = ("name", "name_es")
    filter_horizontal = ("categories",)


@admin.register(Category)
class CategoryAdmin(RoleGatedAdmin):
    list_display = ("name", "order", "is_active")
    list_filter = ("is_active",)
    search_fields = ("name",)
    ordering = ("order", "name")


@admin.register(TournamentRegistration)
class TournamentRegistrationAdmin(RoleGatedAdmin):
    list_display = ("tournament", "user", "category", "status", "created_at")
    list_filter = ("status", "tournament", "category")

    def has_add_permission(self, request):
        return False


@admin.register(NewsPost)
class NewsPostAdmin(RoleGatedAdmin):
    list_display = ("title_localized", "status", "published_at", "in_slider", "created_at")
    list_filter = ("status", "in_slider")
    search_fields = ("title", "title_es", "summary")


@admin.register(ChangeRequest)
class ChangeRequestAdmin(RoleGatedAdmin):
    list_display = (
        "user",
        "requested_skill_level",
        "requested_category",
        "status",
        "handled_by",
        "handled_at",
        "created_at",
    )
    list_filter = ("status",)
    search_fields = ("user__email", "reason")

    def has_add_permission(self, request):
        return False
