"""Malla A1/A3/A4/B2/B11/B12 — API de eventos, torneos, noticias y solicitudes."""

import io
from datetime import timedelta

import pytest
from django.contrib.auth import get_user_model
from django.utils import timezone
from PIL import Image

from apps.events.models import (
    Category,
    ChangeRequest,
    Event,
    EventRegistration,
    NewsPost,
    Tournament,
    TournamentRegistration,
)
from apps.events.services import LevelMismatchError, NewsService, TournamentService

pytestmark = pytest.mark.django_db

MISMATCH_MSG = "No puedes inscribirte en este torneo/liga/queda"


@pytest.fixture
def levels():
    return {
        "principiante": _level("Principiante", 0),
        "intermedio": _level("Intermedio", 1),
        "avanzado": _level("Avanzado", 2),
    }


def _level(name, order):
    from apps.users.models import SkillLevel

    return SkillLevel.objects.create(name=name, order=order)


@pytest.fixture
def cats():
    return {
        "a": Category.objects.create(name="Primera A", order=1),
        "b": Category.objects.create(name="Primera B", order=2),
    }


@pytest.fixture
def player(levels, cats):
    return get_user_model().objects.create_user(
        email="jugador@test.com",
        password="pass12345",
        role="cliente",
        skill_level=levels["intermedio"],
        category=cats["a"],
    )


@pytest.fixture
def client_auth(api_client, player):
    api_client.force_authenticate(player)
    return api_client


def _liga(cats, level=None):
    e = Event.objects.create(
        title="Liga Interna",
        description="Liga",
        event_type=Event.Category.LIGA,
        status=Event.Status.PUBLISHED,
        allow_registration=True,
        start_at=timezone.now() + timedelta(days=2),
        end_at=timezone.now() + timedelta(days=2, hours=2),
        required_skill_level=level,
    )
    e.categories.set([cats["a"]])
    return e


def _png(width, height):
    buf = io.BytesIO()
    Image.new("RGB", (width, height), (20, 120, 60)).save(buf, format="PNG")
    buf.seek(0)
    return buf.read()


class TestLevelMismatchRule:
    """A4: COINCIDENCIA ESTRICTA de nivel; nunca auto-upgrade.

    El admin decide que eventos exigen nivel (``required_skill_level``); el
    nivel del jugador debe coincidir exactamente — ni mas bajo ni mas alto.
    """

    def test_level_below_required_is_rejected(self, client_auth, levels, cats):
        e = _liga(cats, level=levels["avanzado"])
        resp = client_auth.post(f"/api/events/{e.id}/join/", {"category_id": cats["a"].id})
        assert resp.status_code == 403
        assert resp.data["code"] == "level_mismatch"
        assert MISMATCH_MSG in resp.data["detail"]
        assert not EventRegistration.objects.exists()

    def test_level_equal_passes(self, client_auth, levels, cats):
        e = _liga(cats, level=levels["intermedio"])
        resp = client_auth.post(f"/api/events/{e.id}/join/", {"category_id": cats["a"].id})
        assert resp.status_code == 200
        assert EventRegistration.objects.filter(event=e, user__email="jugador@test.com").exists()

    def test_level_higher_is_rejected(self, client_auth, levels, cats):
        """Nivel 4 en evento de nivel 2: TAMBIEN se niega (coincidencia estricta)."""
        e = _liga(cats, level=levels["principiante"])
        resp = client_auth.post(f"/api/events/{e.id}/join/", {"category_id": cats["a"].id})
        assert resp.status_code == 403
        assert resp.data["code"] == "level_mismatch"
        assert not EventRegistration.objects.exists()

    def test_category_outside_event_is_rejected(self, client_auth, cats):
        e = _liga(cats)
        # La categoria del jugador no es de las que acepta el evento.
        e.categories.set([cats["b"]])
        resp = client_auth.post(f"/api/events/{e.id}/join/", {"category_id": cats["b"].id})
        assert resp.status_code == 403
        assert resp.data["code"] == "level_mismatch"

    def test_quedada_with_required_level_validates(self, client_auth, levels, cats):
        """A4: el admin decide — una quedada CON nivel exigido TAMBIEN valida."""
        e = Event.objects.create(
            title="Quedada por nivel",
            description="x",
            event_type=Event.Category.QUEDADA,
            status=Event.Status.PUBLISHED,
            allow_registration=True,
            start_at=timezone.now() + timedelta(days=1),
            end_at=timezone.now() + timedelta(days=1, hours=2),
            required_skill_level=levels["avanzado"],
        )
        e.categories.set([cats["a"]])
        resp = client_auth.post(f"/api/events/{e.id}/join/", {"category_id": cats["a"].id})
        assert resp.status_code == 403
        assert resp.data["code"] == "level_mismatch"

    def test_quedada_without_level_never_blocks(self, client_auth, levels, cats):
        e = Event.objects.create(
            title="Quedada libre",
            description="x",
            event_type=Event.Category.QUEDADA,
            status=Event.Status.PUBLISHED,
            allow_registration=True,
            start_at=timezone.now() + timedelta(days=1),
            end_at=timezone.now() + timedelta(days=1, hours=2),
            required_skill_level=None,
        )
        resp = client_auth.post(f"/api/events/{e.id}/join/")
        assert resp.status_code == 200

    def test_tournament_register_rejects_level(self, api_client, player, levels, cats):
        t = Tournament.objects.create(
            name="Torneo Cerrado",
            start_date=timezone.localdate() + timedelta(days=7),
            end_date=timezone.localdate() + timedelta(days=9),
            capacity=8,
            price="30.00",
            registration_deadline=timezone.now() + timedelta(days=3),
            status=Tournament.Status.OPEN,
            required_skill_level=levels["avanzado"],
        )
        t.categories.set([cats["a"]])
        api_client.force_authenticate(player)
        resp = api_client.post(
            f"/api/tournaments/{t.id}/register/", {"category_id": cats["a"].id}
        )
        assert resp.status_code == 403
        assert resp.data["code"] == "level_mismatch"
        assert not TournamentRegistration.objects.exists()

    def test_error_message_is_the_spec_string(self):
        assert MISMATCH_MSG in str(LevelMismatchError.default_message)

    def test_never_auto_upgrades_the_player(self, client_auth, levels, cats):
        e = _liga(cats, level=levels["avanzado"])
        client_auth.post(f"/api/events/{e.id}/join/", {"category_id": cats["a"].id})
        player = get_user_model().objects.get(email="jugador@test.com")
        assert player.skill_level == levels["intermedio"]


class TestCategoryRequiredRule:
    def test_join_requires_category_when_event_has_categories(self, client_auth, cats):
        e = _liga(cats)
        resp = client_auth.post(f"/api/events/{e.id}/join/")
        assert resp.status_code == 400
        # 400 con mensaje claro — sin categoria por defecto.
        assert "elegir una" in str(resp.data["detail"]).lower()
        assert "para inscribirte" in str(resp.data["detail"]).lower()
        assert not EventRegistration.objects.exists()

    def test_join_persists_category(self, client_auth, cats):
        e = _liga(cats)
        resp = client_auth.post(f"/api/events/{e.id}/join/", {"category_id": cats["a"].id})
        assert resp.status_code == 200
        reg = EventRegistration.objects.get(event=e)
        assert reg.category == cats["a"]

    def test_join_rejects_category_outside_event(self, client_auth, cats):
        e = _liga(cats)
        resp = client_auth.post(f"/api/events/{e.id}/join/", {"category_id": cats["b"].id})
        assert resp.status_code == 400
        assert not EventRegistration.objects.exists()

    def test_categories_endpoint_is_public(self, api_client, cats):
        resp = api_client.get("/api/categories/")
        assert resp.status_code == 200
        assert {c["name"] for c in resp.data["results"]} == {"Primera A", "Primera B"}


class TestChangeRequestAPI:
    """A3 — el usuario pide el cambio; nunca se aplica solo."""

    def test_submit_skill_change(self, client_auth, player, levels):
        resp = client_auth.post(
            "/api/change-requests/",
            {
                "requested_skill_level": levels["avanzado"].id,
                "reason": "Gane el torneo interno",
            },
            format="json",
        )
        assert resp.status_code == 201
        assert resp.data["status"] == "pending"
        player.refresh_from_db()
        assert player.skill_level == levels["intermedio"]

    def test_submit_needs_a_target(self, client_auth):
        resp = client_auth.post(
            "/api/change-requests/", {"reason": "Quiero subir"}, format="json"
        )
        assert resp.status_code == 400

    def test_list_shows_only_own_requests(self, client_auth, player, levels):
        other = get_user_model().objects.create_user(email="otro@test.com", password="pass12345")
        ChangeRequest.objects.create(
            user=other, requested_skill_level=levels["avanzado"], reason="x"
        )
        ChangeRequest.objects.create(
            user=player, requested_skill_level=levels["avanzado"], reason="y"
        )
        resp = client_auth.get("/api/change-requests/")
        assert resp.status_code == 200
        assert len(resp.data) == 1
        assert resp.data[0]["user_email"] == player.email


class TestNewsRules:
    """B11 — imagen obligatoria 1200x630, <= 5 MB; borrador invisible."""

    def test_validate_image_accepts_1200x630(self):
        from django.core.files.uploadedfile import SimpleUploadedFile

        img = SimpleUploadedFile("n.png", _png(1200, 630), content_type="image/png")
        NewsService.validate_image(img)  # no explota

    def test_validate_image_rejects_wrong_dimensions(self):
        from django.core.files.uploadedfile import SimpleUploadedFile

        img = SimpleUploadedFile("n.png", _png(800, 600), content_type="image/png")
        with pytest.raises(ValueError):
            NewsService.validate_image(img)

    def test_validate_image_rejects_missing(self):
        with pytest.raises(ValueError):
            NewsService.validate_image(None)

    def test_validate_image_rejects_oversize(self):
        from django.core.files.uploadedfile import SimpleUploadedFile

        big = SimpleUploadedFile("big.png", b"x" * (5 * 1024 * 1024 + 1))
        with pytest.raises(ValueError):
            NewsService.validate_image(big)

    def test_draft_news_not_in_api_for_clients(self, client_auth):
        NewsPost.objects.create(title="Borrador", body="B", status=NewsPost.Status.DRAFT)
        resp = client_auth.get("/api/news/")
        assert resp.data["results"] == []

    def test_scheduled_news_appears_when_due(self, client_auth):
        NewsPost.objects.create(
            title="Programada",
            body="B",
            status=NewsPost.Status.PUBLISHED,
            published_at=timezone.now() + timedelta(hours=1),
        )
        assert client_auth.get("/api/news/").data["results"] == []
        NewsPost.objects.filter(title="Programada").update(
            published_at=timezone.now() - timedelta(minutes=1)
        )
        assert len(client_auth.get("/api/news/").data["results"]) == 1


class TestTournamentNewFields:
    """B12/B5 — precio por persona y cupos expuestos."""

    def test_price_per_person_and_spots_in_api(self, api_client, player):
        t = Tournament.objects.create(
            name="Torneo",
            start_date=timezone.localdate() + timedelta(days=7),
            end_date=timezone.localdate() + timedelta(days=9),
            capacity=4,
            price="100.00",
            price_per_person="25.00",
            registration_deadline=timezone.now() + timedelta(days=3),
            status=Tournament.Status.OPEN,
        )
        api_client.force_authenticate(player)
        resp = api_client.get(f"/api/tournaments/{t.id}/")
        assert resp.data["price_per_person"] == "25.00"
        assert resp.data["spots_left"] == 4
        assert resp.data["sold_out"] is False

    def test_sold_out_since_stamped_on_full(self):
        t = Tournament.objects.create(
            name="Torneo",
            start_date=timezone.localdate() + timedelta(days=7),
            end_date=timezone.localdate() + timedelta(days=9),
            capacity=1,
            price="10.00",
            registration_deadline=timezone.now() + timedelta(days=3),
            status=Tournament.Status.OPEN,
        )
        other = get_user_model().objects.create_user(email="o1@test.com", password="pass12345")
        TournamentService.register(other, t)
        t.refresh_from_db()
        assert t.sold_out_since is not None


class TestEventApiCategoryCompat:
    def test_category_still_means_event_type(self, api_client):
        """El campo `category` del API sigue siendo el TIPO para el movil."""
        staff = get_user_model().objects.create_user(
            email="gerente@test.com", password="pass12345", role="gerente"
        )
        api_client.force_authenticate(staff)
        resp = api_client.post(
            "/api/events/",
            {"title": "Liga", "description": "x", "category": "liga", "status": "published"},
            format="json",
        )
        assert resp.status_code == 201
        assert resp.data["category"] == "liga"
        assert resp.data["event_type"] == "liga"
        assert Event.objects.get(pk=resp.data["id"]).event_type == Event.Category.LIGA
