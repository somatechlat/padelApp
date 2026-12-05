"""Playwright E2E test fixtures for Andes Padel admin panel."""

import os

import pytest
from playwright.sync_api import Page, sync_playwright

BASE_URL = os.environ.get("E2E_BASE_URL", "")
if not BASE_URL:
    raise RuntimeError(
        "E2E_BASE_URL is required. Production is on a new server/domain; "
        "pass the live admin URL explicitly. No default is baked in."
    )

ADMIN_EMAIL = "admin@andespadelclub.com"
# One password for every demo account, taken from the environment when one is
# supplied (E2E_PASSWORD). Tests import this constant instead of inlining the
# literal, so a run against a stack with throwaway accounts does not have to
# use the public demo password. The default keeps dev behaving as before.
DEMO_PASSWORD = os.environ.get("E2E_PASSWORD", "Andes12345!")
ADMIN_PASSWORD = DEMO_PASSWORD

GERENTE_EMAIL = "gerente@andespadelclub.com"
GERENTE_PASSWORD = DEMO_PASSWORD

RECEPCION_EMAIL = "recepcion@andespadelclub.com"
RECEPCION_PASSWORD = DEMO_PASSWORD

CLIENTE_EMAIL = "cliente@andespadelclub.com"
CLIENTE_PASSWORD = DEMO_PASSWORD


@pytest.fixture(scope="session")
def browser():
    pw = sync_playwright().start()
    br = pw.chromium.launch(headless=True)
    yield br
    br.close()
    pw.stop()


@pytest.fixture
def context(browser):
    ctx = browser.new_context(
        viewport={"width": 1920, "height": 1080},
        base_url=BASE_URL,
    )
    yield ctx
    ctx.close()


@pytest.fixture
def page(context):
    p = context.new_page()
    yield p
    p.close()


@pytest.fixture
def admin_page(context):
    """Authenticated admin (superadmin) page."""
    p = context.new_page()
    _login(p, ADMIN_EMAIL, ADMIN_PASSWORD)
    yield p
    p.close()


@pytest.fixture
def gerente_page(context):
    """Authenticated gerente page."""
    p = context.new_page()
    _login(p, GERENTE_EMAIL, GERENTE_PASSWORD)
    yield p
    p.close()


@pytest.fixture
def recepcion_page(context):
    """Authenticated recepcionista page."""
    p = context.new_page()
    _login(p, RECEPCION_EMAIL, RECEPCION_PASSWORD)
    yield p
    p.close()


def _login(page: Page, email: str, password: str):
    """Login to admin panel via session auth."""
    page.goto(f"{BASE_URL}/adminpanel/login/")
    page.wait_for_load_state("networkidle")
    page.fill('input[name="email"]', email)
    page.fill('input[name="password"]', password)
    page.click('button[type="submit"]')
    page.wait_for_load_state("networkidle")
