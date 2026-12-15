"""Malla A2/A3/A5/H1 — registro con categoria, /me, admin de usuarios y CSV."""

from datetime import date, timedelta

import pytest
from django.contrib.auth import get_user_model
from django.test import Client
from django.utils import timezone

from apps.events.models import Category, ChangeRequest
from apps.users.models import SkillLevel

pytestmark = pytest.mark.django_db

User = get_user_model()


@pytest.fixture
def levels():
    return {
        "intermedio": SkillLevel.objects.create(name="Intermedio", order=1),
        "avanzado": SkillLevel.objects.create(name="Avanzado", order=2),
    }


@pytest.fixture
def cats():
    return {
        "a": Category.objects.create(name="Primera A", order=1),
        "b": Category.objects.create(name="Primera B", order=2),
    }


@pytest.fixture
def player(levels, cats):
    return User.objects.create_user(
        email="jugadora@test.com",
        password="pass12345",
        role="cliente",
        skill_level=levels["intermedio"],
        category=cats["a"],
    )


@pytest.fixture
def panel():
    return Client()


def _staff(role, email):
    return User.objects.create_user(email=email, password="pass12345", role=role)


class TestRegisterWithCategory:
    def test_register_stores_category_and_level(self, api_client, levels, cats):
        resp = api_client.post(
            "/api/auth/register/",
            {
                "email": "nueva@test.com",
                "password": "pass12345",
                "first_name": "Ana",
                "last_name": "Lopez",
                "birth_date": "1990-05-10",
                "skill_level": levels["intermedio"].id,
                "category_id": cats["a"].id,
                "consent_version": "v1",
            },
        )
        assert resp.status_code == 201
        u = User.objects.get(email="nueva@test.com")
        assert u.category == cats["a"]
        assert u.skill_level == levels["intermedio"]

    def test_register_rejects_unknown_category(self, api_client):
        resp = api_client.post(
            "/api/auth/register/",
            {
                "email": "nueva2@test.com",
                "password": "pass12345",
                "first_name": "Ana",
                "last_name": "Lopez",
                "category_id": 999999,
                "consent_version": "v1",
            },
        )
        assert resp.status_code == 400


class TestMeIsReadOnlyForLevelAndCategory:
    """A2: 'solo el admin cambia el nivel/categoria' — /me no puede."""

    def test_patch_cannot_change_level_or_category(self, api_client, player, levels, cats):
        api_client.force_authenticate(player)
        resp = api_client.patch(
            "/api/auth/me/",
            {"skill_level": levels["avanzado"].id, "category": cats["b"].id},
        )
        assert resp.status_code == 200
        player.refresh_from_db()
        assert player.skill_level == levels["intermedio"]
        assert player.category == cats["a"]

    def test_me_exposes_category_name(self, api_client, player):
        api_client.force_authenticate(player)
        resp = api_client.get("/api/auth/me/")
        assert resp.data["category_name"] == "Primera A"
        assert resp.data["skill_level_name"] == "Intermedio"


class TestAdminLevelCategoryActions:
    """A5 — columnas NIVEL/CATEGORIA editables, solo gerente+."""

    def test_manager_can_change_skill_and_category(self, panel, player, levels, cats):
        gerente = _staff("gerente", "gerente-a5@test.com")
        panel.force_login(gerente)
        resp = panel.post(
            "/adminpanel/users/",
            {"action": "change_skill", "user_id": str(player.id), "skill_level_id": str(levels["avanzado"].id)},
        )
        assert resp.status_code == 302
        player.refresh_from_db()
        assert player.skill_level == levels["avanzado"]
        resp = panel.post(
            "/adminpanel/users/",
            {"action": "change_category", "user_id": str(player.id), "category_id": str(cats["b"].id)},
        )
        assert resp.status_code == 302
        player.refresh_from_db()
        assert player.category == cats["b"]

    def test_recepcionista_cannot_change_level(self, panel, player, levels):
        recep = _staff("recepcionista", "recep-a5@test.com")
        panel.force_login(recep)
        resp = panel.post(
            "/adminpanel/users/",
            {"action": "change_skill", "user_id": str(player.id), "skill_level_id": str(levels["avanzado"].id)},
        )
        assert resp.status_code == 403
        player.refresh_from_db()
        assert player.skill_level == levels["intermedio"]

    def test_recepcionista_cannot_change_category(self, panel, player, cats):
        recep = _staff("recepcionista", "recep-a5b@test.com")
        panel.force_login(recep)
        resp = panel.post(
            "/adminpanel/users/",
            {"action": "change_category", "user_id": str(player.id), "category_id": str(cats["b"].id)},
        )
        assert resp.status_code == 403
        player.refresh_from_db()
        assert player.category == cats["a"]

    def test_invalid_value_is_a_flash_not_a_500(self, panel, player):
        gerente = _staff("gerente", "gerente-a5c@test.com")
        panel.force_login(gerente)
        resp = panel.post(
            "/adminpanel/users/",
            {"action": "change_skill", "user_id": str(player.id), "skill_level_id": "999999"},
        )
        assert resp.status_code == 302
        player.refresh_from_db()
        assert player.skill_level.name == "Intermedio"


class TestChangeRequestApproval:
    """A3 — el admin aprueba/rechaza; la aprobacion aplica y notifica."""

    def test_approve_applies_and_notifies(self, panel, player, levels):
        gerente = _staff("gerente", "gerente-a3@test.com")
        cr = ChangeRequest.objects.create(
            user=player, requested_skill_level=levels["avanzado"], reason="Merezco subir"
        )
        panel.force_login(gerente)
        resp = panel.post(
            "/adminpanel/users/",
            {"action": "approve_change_request", "change_request_id": str(cr.id)},
        )
        assert resp.status_code == 302
        player.refresh_from_db()
        cr.refresh_from_db()
        assert player.skill_level == levels["avanzado"]
        assert cr.status == ChangeRequest.Status.APPROVED
        from apps.notifications.models import Notification

        assert Notification.objects.filter(
            user=player, event_type="change_request_approved"
        ).exists()

    def test_reject_keeps_profile_and_notifies(self, panel, player, levels):
        gerente = _staff("gerente", "gerente-a3b@test.com")
        cr = ChangeRequest.objects.create(
            user=player, requested_skill_level=levels["avanzado"], reason="X"
        )
        panel.force_login(gerente)
        resp = panel.post(
            "/adminpanel/users/",
            {"action": "reject_change_request", "change_request_id": str(cr.id)},
        )
        assert resp.status_code == 302
        player.refresh_from_db()
        cr.refresh_from_db()
        assert player.skill_level == levels["intermedio"]
        assert cr.status == ChangeRequest.Status.REJECTED

    def test_double_approve_is_a_flash_not_a_500(self, panel, player, levels):
        gerente = _staff("gerente", "gerente-a3c@test.com")
        cr = ChangeRequest.objects.create(
            user=player, requested_skill_level=levels["avanzado"], reason="X"
        )
        cr.status = ChangeRequest.Status.APPROVED
        cr.save(update_fields=["status"])
        panel.force_login(gerente)
        resp = panel.post(
            "/adminpanel/users/",
            {"action": "approve_change_request", "change_request_id": str(cr.id)},
        )
        assert resp.status_code == 302

    def test_recepcionista_cannot_approve(self, panel, player, levels):
        recep = _staff("recepcionista", "recep-a3@test.com")
        cr = ChangeRequest.objects.create(
            user=player, requested_skill_level=levels["avanzado"], reason="X"
        )
        panel.force_login(recep)
        resp = panel.post(
            "/adminpanel/users/",
            {"action": "approve_change_request", "change_request_id": str(cr.id)},
        )
        assert resp.status_code == 403
        player.refresh_from_db()
        assert player.skill_level == levels["intermedio"]


class TestBirthdaysAndCsv:
    """H1 — cards de cumpleanos, filtro ?bmonth= y CSV filtrado."""

    @pytest.fixture
    def birthday_users(self):
        today = timezone.localdate()
        next_month_day = (today.replace(day=1) + timedelta(days=32)).replace(day=15)
        this_user = User.objects.create_user(
            email="cumple-este@test.com",
            password="pass12345",
            birth_date=date(1990, today.month, min(today.day, 28)),
        )
        next_user = User.objects.create_user(
            email="cumple-proximo@test.com",
            password="pass12345",
            birth_date=date(1990, next_month_day.month, next_month_day.day),
        )
        return this_user, next_user

    def test_birthday_cards_show_count_and_days(self, panel, birthday_users):
        this_user, next_user = birthday_users
        gerente = _staff("gerente", "gerente-h1@test.com")
        panel.force_login(gerente)
        resp = panel.get("/adminpanel/users/")
        assert resp.status_code == 200
        assert resp.context["bday_this"]["count"] == 1
        assert this_user.birth_date.day in resp.context["bday_this"]["days"]
        assert resp.context["bday_next"]["count"] == 1
        assert next_user.birth_date.day in resp.context["bday_next"]["days"]

    def test_bmonth_filter_toggles_the_list(self, panel, birthday_users):
        this_user, next_user = birthday_users
        gerente = _staff("gerente", "gerente-h1b@test.com")
        panel.force_login(gerente)
        resp = panel.get("/adminpanel/users/?bmonth=this")
        listed = list(resp.context["users_list"])
        assert this_user in listed
        assert next_user not in listed
        resp = panel.get("/adminpanel/users/?bmonth=next")
        listed = list(resp.context["users_list"])
        assert next_user in listed
        assert this_user not in listed

    def test_csv_export_owner_only_and_filtered(self, panel, birthday_users):
        this_user, next_user = birthday_users
        dueno = _staff("dueno", "dueno-h1@test.com")
        gerente = _staff("gerente", "gerente-h1c@test.com")
        recep = _staff("recepcionista", "recep-h1@test.com")

        panel.force_login(gerente)
        assert panel.get("/adminpanel/users/?export=csv").status_code == 403
        panel.force_login(recep)
        assert panel.get("/adminpanel/users/?export=csv").status_code == 403

        panel.force_login(dueno)
        resp = panel.get("/adminpanel/users/?export=csv&bmonth=this")
        assert resp.status_code == 200
        assert resp["Content-Type"] == "text/csv"
        content = resp.content.decode()
        assert this_user.email in content
        assert next_user.email not in content
