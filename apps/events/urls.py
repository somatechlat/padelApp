from django.urls import path
from rest_framework.routers import DefaultRouter

from apps.events import views

router = DefaultRouter()
router.register("events", views.EventViewSet, basename="event")
router.register("tournaments", views.TournamentViewSet, basename="tournament")
router.register("open-matches", views.OpenMatchViewSet, basename="open-match")
router.register("news", views.NewsPostViewSet, basename="news")
router.register("change-requests", views.ChangeRequestViewSet, basename="change-request")

urlpatterns = [
    # Slider unico del home (B3): lista publica mezclada.
    path("feed/", views.FeedView.as_view(), name="feed"),
    # Catalogo COMPARTIDO de categorias (A1): torneos, ligas y registro.
    path("categories/", views.CategoryListView.as_view(), name="categories"),
    path(
        "tournament-categories/",
        views.TournamentCategoryListView.as_view(),
        name="tournament-categories",
    ),
] + router.urls
