"""Unit tests for BrowserManager startup retry and blank/error-page auto-recovery."""

import asyncio
import sys
import os
from unittest.mock import AsyncMock, MagicMock

# Allow importing wap/src directly regardless of cwd
WAP_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if WAP_ROOT not in sys.path:
    sys.path.insert(0, WAP_ROOT)

from src.browser_manager import BrowserManager


def _make_mock_locator(visible: bool = False):
    loc = MagicMock()
    loc.count = AsyncMock(return_value=1 if visible else 0)
    loc.first = MagicMock()
    loc.first.is_visible = AsyncMock(return_value=visible)
    loc.first.click = AsyncMock()
    return loc


def _make_mock_page(url: str = "https://web.whatsapp.com/", pane_visible: bool = True):
    page = MagicMock()
    page.url = url
    page.is_closed = MagicMock(return_value=False)
    page.goto = AsyncMock()
    page.keyboard = MagicMock()
    page.keyboard.press = AsyncMock()

    def _locator(sel: str):
        if "#pane-side" in sel or "chat-list" in sel:
            return _make_mock_locator(visible=pane_visible)
        return _make_mock_locator(visible=False)

    page.locator = MagicMock(side_effect=_locator)
    return page


def test_navigate_retries_on_transient_err_network_changed():
    """Startup goto retries transient ERR_NETWORK_CHANGED and succeeds."""
    bm = BrowserManager(user_data_dir="/tmp/pytest_wap_userdata")
    page = _make_mock_page(url="about:blank", pane_visible=True)
    attempts = {"n": 0}

    async def flaky_goto(url, **kwargs):
        attempts["n"] += 1
        if attempts["n"] < 3:
            raise RuntimeError("Page.goto: net::ERR_NETWORK_CHANGED at https://web.whatsapp.com/")
        page.url = url

    page.goto = AsyncMock(side_effect=flaky_goto)
    bm.page = page

    loaded = asyncio.run(bm._navigate_whatsapp_web_locked(max_attempts=3, base_delay=0.01))
    assert loaded is True
    assert attempts["n"] == 3
    assert bm._needs_navigation is False


def test_recover_if_needed_heals_deferred_startup_navigation():
    """If startup retries all fail, recover_if_needed later recovers once network is ready."""
    bm = BrowserManager(user_data_dir="/tmp/pytest_wap_userdata")
    page = _make_mock_page(url="about:blank", pane_visible=True)
    page.goto = AsyncMock(side_effect=RuntimeError("Page.goto: net::ERR_NETWORK_CHANGED at https://web.whatsapp.com/"))
    bm.page = page

    loaded = asyncio.run(bm._navigate_whatsapp_web_locked(max_attempts=2, base_delay=0.01))
    assert loaded is False
    assert bm._needs_navigation is True
    assert bm._needs_page_recovery() is True

    # Simulate network now healthy
    async def healthy_goto(url, **kwargs):
        page.url = url

    page.goto = AsyncMock(side_effect=healthy_goto)
    status = asyncio.run(bm.recover_if_needed(min_interval=0.0, base_delay=0.01))
    assert status == "WORKING"
    assert bm._needs_navigation is False
    assert bm._needs_page_recovery() is False


def test_needs_page_recovery_detects_blank_and_chrome_error_without_reloading_healthy():
    """Blank or chrome-error URLs trigger recovery; active WhatsApp Web URLs never reload."""
    bm = BrowserManager(user_data_dir="/tmp/pytest_wap_userdata")

    bm.page = _make_mock_page(url="about:blank", pane_visible=False)
    assert bm._needs_page_recovery() is True

    bm.page = _make_mock_page(url="chrome-error://chromewebdata/", pane_visible=False)
    assert bm._needs_page_recovery() is True

    healthy_page = _make_mock_page(url="https://web.whatsapp.com/", pane_visible=True)
    bm.page = healthy_page
    bm._needs_navigation = False
    assert bm._needs_page_recovery() is False

    status = asyncio.run(bm.recover_if_needed(min_interval=0.0, base_delay=0.01))
    assert status == "WORKING"
    healthy_page.goto.assert_not_called()


def test_intentional_shutdown_blocks_recovery():
    """Watchdog recovery must not re-open browser after intentional shutdown()."""
    bm = BrowserManager(user_data_dir="/tmp/pytest_wap_userdata")
    bm.context = MagicMock()
    bm.context.close = AsyncMock()
    bm.playwright = MagicMock()
    bm.playwright.stop = AsyncMock()

    asyncio.run(bm.shutdown())
    assert bm._intentional_shutdown is True
    assert bm.status == "STOPPED"

    status = asyncio.run(bm.recover_if_needed(min_interval=0.0))
    assert status == "STOPPED"
