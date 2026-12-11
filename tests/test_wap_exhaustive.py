"""Exhaustive positive, negative, boundary, and security tests for WAP HTTP API.

Safety guarantees:
- Never sends real WhatsApp messages or triggers real deletions on active chats.
- Never starts or restarts the host automation service (wabot) or kills WAP itself.
- Restores all mutable configuration and schedule state cleanly after round-trip tests.
"""

import io
import os
import time
import urllib.parse
import pytest
import requests

WAP_URL = os.getenv("WAP_URL", "http://127.0.0.1:3001").rstrip("/")
WAHA_URL = os.getenv("WAHA_URL", "http://127.0.0.1:3005").rstrip("/")

# Bypass shell HTTP_PROXY/HTTPS_PROXY when hitting local or LAN test targets directly.
http = requests.Session()
http.trust_env = False


def _make_dummy_png() -> bytes:
    """Builds a minimal valid PNG in memory using Pillow if available, else raw 1x1 PNG."""
    try:
        from PIL import Image

        buf = io.BytesIO()
        Image.new("RGB", (120, 80), color=(20, 40, 80)).save(buf, format="PNG")
        return buf.getvalue()
    except Exception:
        # Valid 1x1 RGB PNG fallback
        return (
            b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
            b"\x08\x02\x00\x00\x00\x90wS\xde\x00\x00\x00\x0cIDATx\x9cc```\x00\x00"
            b"\x00\x04\x00\x01\xf6\x178U\x00\x00\x00\x00IEND\xaeB`\x82"
        )


def _wap_is_working() -> bool:
    """Checks whether the live WAP Playwright session is authenticated."""
    r = http.get(f"{WAP_URL}/api/status", timeout=15)
    return r.status_code == 200 and r.json().get("status") == "WORKING"


class TestUIAndDocsRoutes:
    """HTML dashboard, login page, and OpenAPI schema routes."""

    @pytest.mark.parametrize("path", ["/", "/dashboard", "/login"])
    def test_html_pages_return_200(self, path):
        r = http.get(f"{WAP_URL}{path}", timeout=10)
        assert r.status_code == 200
        assert "text/html" in r.headers.get("content-type", "")
        assert "<html" in r.text.lower()

    def test_openapi_docs_reachable(self):
        r = http.get(f"{WAP_URL}/openapi.json", timeout=10)
        assert r.status_code == 200
        schema = r.json()
        assert "paths" in schema
        for expected_route in [
            "/api/status",
            "/api/status/unified",
            "/api/calls",
            "/api/config",
            "/api/engine/switch",
            "/api/schedules",
            "/api/benchmark",
            "/api/supervisor/services",
        ]:
            assert expected_route in schema["paths"]


class TestConfigAndEngineValidation:
    """Config masking, Pydantic boundary validation, and safe engine switch round-trip."""

    def test_get_config_masks_sensitive_auth_fields(self):
        r = http.get(f"{WAP_URL}/api/config", timeout=10)
        assert r.status_code == 200
        data = r.json()
        assert "engine" in data
        assert "defaults" in data
        if "phone_number" in data:
            assert data["phone_number"] == "***masked***"
        if "auth" in data and isinstance(data["auth"], dict):
            assert "configured" in data["auth"]
            assert "phone_number" not in data["auth"]

    @pytest.mark.parametrize(
        "payload",
        [
            {"period_seconds": 59},
            {"period_seconds": 86401},
            {"jitter_percentage": -1},
            {"jitter_percentage": 51},
            {"period_seconds": "not-an-int"},
        ],
    )
    def test_post_config_invalid_boundaries_return_422(self, payload):
        r = http.post(f"{WAP_URL}/api/config", json=payload, timeout=10)
        assert r.status_code == 422

    def test_post_config_valid_boundary_roundtrip(self):
        orig = http.get(f"{WAP_URL}/api/config", timeout=10).json()
        orig_defaults = orig.get("defaults", {})
        try:
            r = http.post(
                f"{WAP_URL}/api/config",
                json={"period_seconds": 60, "jitter_percentage": 0, "unread_label": "unread test"},
                timeout=10,
            )
            assert r.status_code == 200
            body = r.json()
            assert body["success"] is True
            assert body["config"]["defaults"]["period_seconds"] == 60
            assert body["config"]["defaults"]["jitter_percentage"] == 0
        finally:
            http.post(
                f"{WAP_URL}/api/config",
                json={
                    "period_seconds": orig_defaults.get("period_seconds", 600),
                    "jitter_percentage": orig_defaults.get("jitter_percentage", 15),
                    "unread_label": orig_defaults.get("unread_label", "unread message"),
                },
                timeout=10,
            )

    @pytest.mark.parametrize("engine_name", ["", "rust", "go", "invalid_engine", "WAP"])
    def test_switch_engine_invalid_returns_422(self, engine_name):
        r = http.post(f"{WAP_URL}/api/engine/switch", json={"engine": engine_name}, timeout=10)
        assert r.status_code == 422

    def test_switch_engine_roundtrip_preserves_original(self):
        orig_engine = http.get(f"{WAP_URL}/api/config", timeout=10).json().get("engine", "wap")
        alternate = "waha" if orig_engine == "wap" else "wap"
        try:
            r = http.post(f"{WAP_URL}/api/engine/switch", json={"engine": alternate}, timeout=10)
            assert r.status_code == 200
            data = r.json()
            assert data["success"] is True
            assert data["engine"] == alternate
            if alternate == "waha":
                assert data["loginUrl"].endswith(":3000/dashboard")
            else:
                assert data["loginUrl"].endswith(":3001/login?engine=wap")
        finally:
            restore = http.post(f"{WAP_URL}/api/engine/switch", json={"engine": orig_engine}, timeout=10)
            assert restore.status_code == 200
            assert http.get(f"{WAP_URL}/api/config", timeout=10).json().get("engine") == orig_engine

    @pytest.mark.parametrize(
        "payload",
        [
            {"filter_mode": "blacklist", "max_calls": 10},
            {"filter_mode": "all", "max_calls": 0},
            {"filter_mode": "all", "max_calls": 101},
        ],
    )
    def test_call_extraction_invalid_config_returns_422(self, payload):
        r = http.post(f"{WAP_URL}/api/config/call-extraction", json=payload, timeout=10)
        assert r.status_code == 422

    @pytest.mark.parametrize(
        "payload",
        [
            {"delay_seconds": 0.4, "mode": "wap"},
            {"delay_seconds": 10.1, "mode": "wap"},
            {"delay_seconds": 1.5, "mode": "invalid"},
        ],
    )
    def test_testing_config_invalid_values_return_422(self, payload):
        r = http.post(f"{WAP_URL}/api/config/testing", json=payload, timeout=10)
        assert r.status_code == 422


class TestSchedulesValidationAndBulkRoundtrip:
    """Negative index/payload tests and bulk save roundtrip on /api/schedules."""

    def test_bulk_schedules_missing_field_returns_422(self):
        r = http.post(f"{WAP_URL}/api/schedules", json={"wrong": []}, timeout=10)
        assert r.status_code == 422

    def test_add_schedule_missing_required_fields_returns_422(self):
        r = http.post(f"{WAP_URL}/api/schedules/add", json={"contact_name": "OnlyName"}, timeout=10)
        assert r.status_code == 422

    @pytest.mark.parametrize("bad_idx", [-1, 99999])
    def test_edit_nonexistent_schedule_returns_404(self, bad_idx):
        r = http.put(
            f"{WAP_URL}/api/schedules/{bad_idx}",
            json={"contact_name": "Test Contact", "message": "Hello", "schedules": []},
            timeout=10,
        )
        assert r.status_code == 404

    @pytest.mark.parametrize("bad_idx", [-1, 99999])
    def test_delete_nonexistent_schedule_returns_404(self, bad_idx):
        r = http.delete(f"{WAP_URL}/api/schedules/{bad_idx}", timeout=10)
        assert r.status_code == 404

    def test_bulk_schedules_save_and_restore(self):
        orig = http.get(f"{WAP_URL}/api/schedules", timeout=10).json()["schedules"]
        try:
            temp_item = {
                "contact_name": "__pytest_temp_contact__",
                "message": "Temp schedule body",
                "schedules": [{"type": "daily", "start_time": "23:55", "end_time": "23:59"}],
            }
            r = http.post(f"{WAP_URL}/api/schedules", json={"schedules": orig + [temp_item]}, timeout=10)
            assert r.status_code == 200
            assert r.json()["count"] == len(orig) + 1
        finally:
            http.post(f"{WAP_URL}/api/schedules", json={"schedules": orig}, timeout=10)
            restored = http.get(f"{WAP_URL}/api/schedules", timeout=10).json()["schedules"]
            assert len(restored) == len(orig)


class TestSupervisorAndBenchmarkEndpoints:
    """Supervisor inspection/negative actions and 4-engine benchmark schema."""

    def test_get_supervisor_services_schema(self):
        r = http.get(f"{WAP_URL}/api/supervisor/services", timeout=10)
        assert r.status_code == 200
        data = r.json()
        assert "supervisorAvailable" in data
        assert "services" in data and isinstance(data["services"], list)
        assert len(data["services"]) >= 1

    def test_get_process_status_unknown_process_negative(self):
        r = http.get(f"{WAP_URL}/api/supervisor/process/nonexistent_proc_999/status", timeout=10)
        assert r.status_code == 200
        data = r.json()
        assert data["name"] == "nonexistent_proc_999"
        assert data["statename"] == "UNKNOWN"
        assert data["pid"] == 0

    def test_control_process_invalid_action_returns_400(self):
        r = http.post(f"{WAP_URL}/api/supervisor/process/wabot/invalid_action", timeout=10)
        assert r.status_code == 400

    def test_control_process_unknown_service_returns_500(self):
        r = http.post(f"{WAP_URL}/api/supervisor/process/nonexistent_proc_999/stop", timeout=10)
        assert r.status_code == 500

    def test_get_process_logs_wabot(self):
        r = http.get(f"{WAP_URL}/api/supervisor/process/wabot/logs", timeout=10)
        assert r.status_code == 200
        data = r.json()
        assert data["name"] == "wabot"
        assert "stdout" in data and "stderr" in data

    def test_get_benchmark_all_four_engines(self):
        r = http.get(f"{WAP_URL}/api/benchmark", timeout=20)
        assert r.status_code == 200
        data = r.json()
        assert "timestamp" in data
        assert data.get("activeEngine") in ("wap", "waha")
        for key in ("wap", "waha", "wap_go", "wap_rust"):
            assert key in data
            for field in ("name", "port", "online", "status", "authenticated", "latencyMs", "memory", "cpu"):
                assert field in data[key]


class TestStatusAndAuthEndpoints:
    """Engine-specific /api/status, /api/qr, and /api/auth/request-code validation."""

    def test_status_explicit_engines_and_invalid_engine(self):
        r_wap = http.get(f"{WAP_URL}/api/status?engine=wap", timeout=15)
        assert r_wap.status_code == 200
        assert r_wap.json()["engine"] == "playwright"

        r_waha = http.get(f"{WAP_URL}/api/status?engine=waha", timeout=15)
        assert r_waha.status_code == 200
        assert r_waha.json()["engine"] == "waha"
        assert "status" in r_waha.json()

        r_bad = http.get(f"{WAP_URL}/api/status?engine=invalid", timeout=10)
        assert r_bad.status_code == 422

    @pytest.mark.parametrize("query", ["format=svg", "engine=wap_go", "engine=invalid"])
    def test_qr_invalid_params_return_422(self, query):
        r = http.get(f"{WAP_URL}/api/qr?{query}", timeout=10)
        assert r.status_code == 422

    @pytest.mark.parametrize(
        "payload",
        [
            {},
            {"countryCode": "+1"},
            {"phoneNumber": "1234567890", "engine": "invalid"},
        ],
    )
    def test_request_code_invalid_payload_returns_422(self, payload):
        r = http.post(f"{WAP_URL}/api/auth/request-code", json=payload, timeout=10)
        assert r.status_code == 422

    def test_request_code_wap_when_already_logged_in(self):
        if not _wap_is_working():
            pytest.skip("WAP session not in WORKING state")
        r = http.post(
            f"{WAP_URL}/api/auth/request-code",
            json={"phoneNumber": "1234567890", "countryCode": "+1", "engine": "wap"},
            timeout=20,
        )
        assert r.status_code == 200
        data = r.json()
        assert data.get("success") is True
        assert data.get("already_logged_in") is True


class TestMessagingAndMediaNegativePaths:
    """Strict input validation, security traversal checks, and non-destructive send/delete tests."""

    @pytest.mark.parametrize(
        "payload",
        [
            {},
            {"chatId": "1234567890"},
            {"text": "Hello"},
            {"chatId": "1234567890", "text": "Hello", "engine": "wap_go"},
        ],
    )
    def test_send_text_invalid_schema_returns_422(self, payload):
        r = http.post(f"{WAP_URL}/api/sendText", json=payload, timeout=10)
        assert r.status_code == 422

    def test_send_text_nonexistent_contact_returns_404_without_sending(self):
        if not _wap_is_working():
            pytest.skip("WAP session not in WORKING state")
        r = http.post(
            f"{WAP_URL}/api/sendText",
            json={"chatId": "NonExistent_Pytest_Target_99999", "text": "Should never send", "engine": "wap"},
            timeout=25,
        )
        assert r.status_code == 404

    def test_send_image_validation_and_missing_file_errors(self):
        r_empty = http.post(f"{WAP_URL}/api/sendImage", json={}, timeout=10)
        assert r_empty.status_code == 422

        r_bad_eng = http.post(
            f"{WAP_URL}/api/sendImage",
            json={"chatId": "1234567890", "file_path": "/tmp/a.png", "engine": "wap_rust"},
            timeout=10,
        )
        assert r_bad_eng.status_code == 422

        r_no_img = http.post(f"{WAP_URL}/api/sendImage", json={"chatId": "1234567890"}, timeout=10)
        assert r_no_img.status_code == 400

        r_missing_path = http.post(
            f"{WAP_URL}/api/sendImage",
            json={"chatId": "1234567890", "file_path": "/nonexistent_dir_99999/missing.png"},
            timeout=10,
        )
        assert r_missing_path.status_code == 400

    def test_upload_rejects_empty_and_unsupported_extension(self):
        r_empty = http.post(f"{WAP_URL}/api/media/upload", timeout=10)
        assert r_empty.status_code == 422

        r_txt = http.post(
            f"{WAP_URL}/api/media/upload",
            files={"file": ("malware.txt", b"not-an-image", "text/plain")},
            timeout=10,
        )
        assert r_txt.status_code == 400

    def test_media_upload_serve_and_personalize_negative(self):
        png_bytes = _make_dummy_png()
        r_up = http.post(
            f"{WAP_URL}/api/media/upload",
            files={"file": ("pytest_card.png", png_bytes, "image/png")},
            timeout=10,
        )
        assert r_up.status_code == 200
        up_data = r_up.json()
        assert up_data["success"] is True

        r_get = http.get(f"{WAP_URL}{up_data['url']}", timeout=10)
        assert r_get.status_code == 200
        assert r_get.content == png_bytes

        # Non-existent file and path traversal probe must both return 404
        assert http.get(f"{WAP_URL}/api/media/nonexistent_file_99999.png", timeout=10).status_code == 404
        encoded_trav = urllib.parse.quote("../../etc/passwd", safe="")
        assert http.get(f"{WAP_URL}/api/media/{encoded_trav}", timeout=10).status_code == 404

    def test_personalize_missing_source_returns_400(self):
        r_empty = http.post(f"{WAP_URL}/api/media/personalize", json={}, timeout=10)
        assert r_empty.status_code == 400

        r_bad = http.post(
            f"{WAP_URL}/api/media/personalize",
            json={"file_path": "/nonexistent_dir_99999/card.png", "name": "Test User"},
            timeout=10,
        )
        assert r_bad.status_code == 400

    @pytest.mark.parametrize(
        "payload",
        [
            {},
            {"prompt": "Happy Holidays", "count": 0},
            {"prompt": "Happy Holidays", "count": 9},
        ],
    )
    def test_ai_generate_invalid_bounds_return_422(self, payload):
        r = http.post(f"{WAP_URL}/api/media/ai-generate", json=payload, timeout=10)
        assert r.status_code == 422


class TestContactsChatsMessagesCallsAndMaintenance:
    """Read-only extraction queries and safe nonexistent-target failures."""

    def test_contacts_search_positive_and_no_match(self):
        r_all = http.get(f"{WAP_URL}/api/contacts", timeout=25)
        assert r_all.status_code == 200
        assert isinstance(r_all.json(), list)

        r_none = http.get(f"{WAP_URL}/api/contacts?search=ZZZ_NO_MATCH_PYTEST_99999", timeout=25)
        assert r_none.status_code == 200
        assert r_none.json() == []

    def test_chats_limit_and_unread_filter(self):
        r = http.get(f"{WAP_URL}/api/chats?limit=3&unreadOnly=true", timeout=25)
        assert r.status_code == 200
        chats = r.json()
        assert isinstance(chats, list)
        assert len(chats) <= 3

    def test_get_messages_nonexistent_chat_returns_empty_list(self):
        r = http.get(f"{WAP_URL}/api/chats/NonExistent_Pytest_Chat_99999/messages?limit=5", timeout=25)
        assert r.status_code == 200
        assert r.json() == []

    def test_delete_message_nonexistent_chat_returns_400(self):
        r = http.delete(f"{WAP_URL}/api/chats/NonExistent_Pytest_Chat_99999/messages/fake_msg_1", timeout=25)
        assert r.status_code == 400

    @pytest.mark.parametrize("bad_query", ["type=sms", "format=xml", "engine=wap_go"])
    def test_calls_invalid_query_params_return_422(self, bad_query):
        r = http.get(f"{WAP_URL}/api/calls?{bad_query}", timeout=10)
        assert r.status_code == 422

    def test_calls_filter_combinations(self):
        r_video = http.get(f"{WAP_URL}/api/calls?limit=5&type=video", timeout=25)
        assert r_video.status_code == 200
        for c in r_video.json().get("calls", []):
            assert c.get("type") == "video"

        r_missed = http.get(f"{WAP_URL}/api/calls?limit=5&missedOnly=true", timeout=25)
        assert r_missed.status_code == 200
        for c in r_missed.json().get("calls", []):
            assert c.get("status") == "missed"

        r_none = http.get(f"{WAP_URL}/api/calls?limit=5&contact=ZZZ_NO_MATCH_99999", timeout=25)
        assert r_none.status_code == 200
        assert r_none.json()["count"] == 0
        assert r_none.json()["calls"] == []

        r_waha_raw = http.get(f"{WAP_URL}/api/calls?engine=waha&format=raw", timeout=10)
        assert r_waha_raw.status_code == 200
        assert r_waha_raw.json() == []

        r_waha_clean = http.get(f"{WAP_URL}/api/calls?engine=waha&removeWarnings=true", timeout=10)
        assert r_waha_clean.status_code == 200
        assert "warnings" not in r_waha_clean.json()

    def test_auto_clean_media_nonexistent_group_returns_500_safely(self):
        if not _wap_is_working():
            pytest.skip("WAP session not in WORKING state")
        r = http.post(
            f"{WAP_URL}/api/maintenance/auto-clean-media",
            json={"chatId": "NonExistent_Pytest_Group_99999", "olderThanHours": 48, "deleteForEveryone": False},
            timeout=25,
        )
        assert r.status_code == 500
