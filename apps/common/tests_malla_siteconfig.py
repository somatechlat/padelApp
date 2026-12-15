"""SiteConfig — the shared ground truth every other feature consumes (malla).

The singleton must exist with the operator-approved defaults, be reachable
from ``apps.common.services.site_config()``, and expose the F9 sales-alert
role list and the parsed booking durations.
"""

import pytest

from apps.common.models import SiteConfig

pytestmark = pytest.mark.django_db


class TestSiteConfigSingleton:
    def test_load_creates_the_single_row(self):
        first = SiteConfig.load()
        second = SiteConfig.load()
        assert first.pk == second.pk == 1
        assert SiteConfig.objects.count() == 1

    def test_site_config_helper_returns_the_same_row(self):
        from apps.common.services import site_config

        assert site_config().pk == SiteConfig.load().pk

    def test_unreadable_table_raises_loudly(self):
        """NO SILENT FALLBACKS: a missing/unreadable table is an error."""
        from unittest import mock

        from django.db import DatabaseError

        with mock.patch(
            "apps.common.models.SiteConfig.objects.get_or_create",
            side_effect=DatabaseError("relation does not exist"),
        ):
            with pytest.raises(RuntimeError, match="SiteConfig is unreadable"):
                SiteConfig.load()

    def test_defaults_match_the_agreed_values(self):
        config = SiteConfig.load()
        assert config.booking_durations == "60,90,120"
        assert config.slot_minutes == 30
        assert config.players_min == 1
        assert config.players_max == 8
        assert config.image_max_bytes == 5242880
        assert config.image_max_px == 1920
        assert config.image_quality == 85
        assert config.password_min_length == 8
        assert config.min_age == 18
        assert config.currency_symbol == "$"
        assert config.consent_version == "1.0"
        assert config.notify_sales_superadmin is True
        assert config.notify_sales_dueno is True
        assert config.notify_sales_gerente is False
        assert config.notify_sales_recepcionista is False


class TestSiteConfigHelpers:
    def test_booking_durations_list_parses_the_csv(self):
        config = SiteConfig.load()
        assert config.booking_durations_list == [60, 90, 120]

    def test_booking_durations_list_survives_a_messy_value(self):
        config = SiteConfig.load()
        config.booking_durations = "60, 90,abc,,120,-5"
        config.save(update_fields=["booking_durations"])
        assert config.booking_durations_list == [60, 90, 120]

    def test_sales_alert_roles_default_to_superadmin_and_dueno(self):
        config = SiteConfig.load()
        assert config.sales_alert_roles == ["superadmin", "dueno"]

    def test_sales_alert_roles_follow_the_checkboxes(self):
        config = SiteConfig.load()
        config.notify_sales_gerente = True
        config.notify_sales_dueno = False
        config.save()
        assert config.sales_alert_roles == ["superadmin", "gerente"]
