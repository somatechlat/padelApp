"""E2E tests: Admin panel tariffs (price bands per court, per day, per hour)."""

import pytest
from playwright.sync_api import Page

pytestmark = pytest.mark.e2e


def _named(page: Page, name: str):
    return page.locator(f'input[name="{name}"], textarea[name="{name}"], select[name="{name}"]')


class TestTariffs:
    """Test the Tarifas screen that replaced the price rules inside Ajustes."""

    def test_tariffs_page_loads(self, admin_page: Page):
        admin_page.goto("/adminpanel/tariffs/")
        admin_page.wait_for_load_state("networkidle")
        assert admin_page.locator("table, .card, .section-title").count() >= 1

    def test_tariffs_shows_price_rules(self, admin_page: Page):
        admin_page.goto("/adminpanel/tariffs/")
        content = admin_page.content().lower()
        assert "precio" in content or "tarifa" in content

    def test_tariffs_band_form_fields(self, admin_page: Page):
        """The band modal must carry every field of the poster's pricing model."""
        admin_page.goto("/adminpanel/tariffs/")
        admin_page.wait_for_load_state("networkidle")
        for name in ("name", "court", "day_of_week", "scope", "start_time", "end_time", "price"):
            assert _named(admin_page, name).count() > 0, f"Tarifas form missing field {name}"

    def test_tariffs_shows_base_price_note(self, admin_page: Page):
        """The operator must see the fallback rule: no band = court base price."""
        admin_page.goto("/adminpanel/tariffs/")
        content = admin_page.content().lower()
        assert "precio base" in content

    def test_tariffs_nav_tab_exists(self, admin_page: Page):
        admin_page.goto("/adminpanel/tariffs/")
        nav = admin_page.locator("aside nav")
        assert nav.locator("a", has_text="Tarifas").count() >= 1
