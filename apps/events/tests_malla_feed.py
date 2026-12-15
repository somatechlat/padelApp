"""Malla B3/B5/B6/B7 — contrato del feed unico del home (`GET /api/feed/`)."""

from datetime import timedelta

import pytest
from django.contrib.auth import get_user_model
from django.utils import timezone

from apps.events.models import (
    Event,
    EventRegistration,
    NewsPost,
    Tournament,
    TournamentRegistration,
)

pytestmark = pytest.mark.django_db

FEED_KEYS = {
    "kind",
    "id",
    "title",
    "summary",
    "image",
    "date",
    "start_time",
    "end_time",
    "spots_left",
    "capacity",
    "sold_out",
    "detail_type",
    "detail_id",
}


@pytest.fixture
def user():
    return get_user_model().objects.create_user(email="f@test.com", password="pass12345")


def _event(**kw):
    defaults = {
        "title": "Quedada manana",
        "description": "Partido amistoso",
        "event_type": Event.Category.QUEDADA,
        "status": Event.Status.PUBLISHED,
        "start_at": timezone.now() + timedelta(days=1),
        "end_at": timezone.now() + timedelta(days=1, hours=2),
        "capacity": 0,
    }
    defaults.update(kw)
    return Event.objects.create(**defaults)


def _tournament(**kw):
    defaults = {
        "name": "Torneo Apertura",
        "start_date": timezone.localdate() + timedelta(days=10),
        "end_date": timezone.localdate() + timedelta(days=12),
        "capacity": 8,
        "price": "25.00",
        "registration_deadline": timezone.now() + timedelta(days=5),
        "status": Tournament.Status.OPEN,
    }
    defaults.update(kw)
    return Tournament.objects.create(**defaults)


class TestFeedContract:
    def test_feed_is_public_and_a_bare_list(self, api_client):
        resp = api_client.get("/api/feed/")
        assert resp.status_code == 200
        assert isinstance(resp.data, list)

    def test_item_shape(self, api_client):
        _event()
        resp = api_client.get("/api/feed/")
        assert len(resp.data) == 1
        item = resp.data[0]
        assert set(item.keys()) == FEED_KEYS
        assert item["detail_type"] == item["kind"]
        assert item["detail_id"] == item["id"]

    def test_event_kind_and_times(self, api_client):
        _event()
        item = api_client.get("/api/feed/").data[0]
        assert item["kind"] == "event"
        assert item["detail_type"] == "event"
        assert len(item["start_time"]) == 5 and item["start_time"][2] == ":"
        assert len(item["end_time"]) == 5 and item["end_time"][2] == ":"
        expected = timezone.localtime(timezone.now() + timedelta(days=1)).strftime("%Y-%m-%d")
        assert item["date"] == expected

    def test_liga_maps_to_league_kind(self, api_client):
        _event(event_type=Event.Category.LIGA, title="Liga Interna")
        item = api_client.get("/api/feed/").data[0]
        assert item["kind"] == "league"
        assert item["detail_type"] == "league"

    def test_tournament_kind_has_no_times(self, api_client):
        _tournament()
        item = api_client.get("/api/feed/").data[0]
        assert item["kind"] == "tournament"
        assert item["start_time"] == ""
        assert item["end_time"] == ""

    def test_news_kind(self, api_client):
        NewsPost.objects.create(title="Novedad", body="Cuerpo", status=NewsPost.Status.PUBLISHED)
        item = api_client.get("/api/feed/").data[0]
        assert item["kind"] == "news"
        assert item["title"] == "Novedad"
        assert item["spots_left"] is None

    def test_ordered_by_date(self, api_client):
        _event(title="Lejos", start_at=timezone.now() + timedelta(days=5))
        _event(title="Cerca", start_at=timezone.now() + timedelta(days=1))
        titles = [i["title"] for i in api_client.get("/api/feed/").data]
        assert titles == ["Cerca", "Lejos"]

    def test_event_without_start_is_skipped_not_fabricated(self, api_client):
        """Sin start_at no hay 'date' real: se omite el item, no se inventa."""
        _event(start_at=None, end_at=None, title="Sin hora")
        assert api_client.get("/api/feed/").data == []

    def test_news_summary_is_its_own_field(self, api_client):
        """El resumen es el campo 'summary' — nunca se rellena con el cuerpo."""
        NewsPost.objects.create(
            title="N",
            body="Cuerpo largo que no debe aparecer como resumen",
            status=NewsPost.Status.PUBLISHED,
        )
        item = api_client.get("/api/feed/").data[0]
        assert item["summary"] == ""


class TestFeedVisibility:
    def test_draft_event_hidden(self, api_client):
        _event(status=Event.Status.DRAFT)
        assert api_client.get("/api/feed/").data == []

    def test_out_of_slider_hidden(self, api_client):
        _event(in_slider=False)
        _tournament(in_slider=False)
        NewsPost.objects.create(
            title="N", body="B", status=NewsPost.Status.PUBLISHED, in_slider=False
        )
        assert api_client.get("/api/feed/").data == []

    def test_draft_tournament_hidden(self, api_client):
        _tournament(status=Tournament.Status.DRAFT)
        assert api_client.get("/api/feed/").data == []

    def test_scheduled_news_hidden_until_due(self, api_client):
        NewsPost.objects.create(
            title="Futura",
            body="B",
            status=NewsPost.Status.PUBLISHED,
            published_at=timezone.now() + timedelta(hours=2),
        )
        assert api_client.get("/api/feed/").data == []

    def test_sold_out_hidden_after_48h(self, api_client, user):
        e = _event(capacity=1)
        EventRegistration.objects.create(event=e, user=user)
        e.sold_out_since = timezone.now() - timedelta(hours=49)
        e.save(update_fields=["sold_out_since"])
        assert api_client.get("/api/feed/").data == []

    def test_sold_out_still_visible_before_48h(self, api_client, user):
        e = _event(capacity=1)
        EventRegistration.objects.create(event=e, user=user)
        e.sold_out_since = timezone.now() - timedelta(hours=47)
        e.save(update_fields=["sold_out_since"])
        items = api_client.get("/api/feed/").data
        assert len(items) == 1
        assert items[0]["sold_out"] is True


class TestFeedSpots:
    def test_unlimited_capacity_reports_null_spots(self, api_client):
        _event(capacity=0)
        item = api_client.get("/api/feed/").data[0]
        assert item["capacity"] == 0
        assert item["spots_left"] is None
        assert item["sold_out"] is False

    def test_event_spots_left_counts_going(self, api_client, user):
        e = _event(capacity=3)
        EventRegistration.objects.create(event=e, user=user)
        item = api_client.get("/api/feed/").data[0]
        assert item["spots_left"] == 2
        assert item["sold_out"] is False

    def test_tournament_spots_left_uses_active_registrations(self, api_client, user):
        t = _tournament(capacity=2)
        TournamentRegistration.objects.create(tournament=t, user=user)
        item = api_client.get("/api/feed/").data[0]
        assert item["spots_left"] == 1
