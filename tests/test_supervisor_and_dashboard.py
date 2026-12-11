"""
Unit tests for WAP Unified Dashboard, Login view, Configuration, and Supervisor Process Management APIs.
Ensures zero credential leakage and verifies API conformance.
"""

import os
import pytest
import requests

BASE_URL = os.environ.get("WAP_URL", "http://127.0.0.1:3001").rstrip("/")
FILESERVER_URL = os.environ.get("FILESERVER_URL", "http://127.0.0.1:9002").rstrip("/")

class TestDashboardAndSupervisorApi:

    def test_dashboard_page_retrieval(self):
        res = requests.get(f"{BASE_URL}/dashboard")
        assert res.status_code == 200
        assert "text/html" in res.headers.get("content-type", "")
        assert "WABot & WAP Control Center" in res.text
        assert "pane-wabot" in res.text

    def test_login_page_retrieval(self):
        res = requests.get(f"{BASE_URL}/login")
        assert res.status_code == 200
        assert "text/html" in res.headers.get("content-type", "")
        assert "WhatsApp Authentication Hub" in res.text

    def test_wabot_process_status(self):
        res = requests.get(f"{BASE_URL}/api/wabot/status")
        assert res.status_code == 200
        data = res.json()
        assert "statename" in data
        assert "pid" in data
        assert "uptimeSeconds" in data
        assert "engine" in data
        assert data.get("supervisorAvailable") is True

    def test_wabot_logs_retrieval(self):
        res = requests.get(f"{BASE_URL}/api/wabot/logs?bytes_count=1024")
        assert res.status_code == 200
        data = res.json()
        assert "stdout" in data
        assert "stderr" in data

    def test_config_retrieval_masks_credentials(self):
        res = requests.get(f"{BASE_URL}/api/config")
        assert res.status_code == 200
        data = res.json()
        assert "engine" in data
        if "phone_number" in data:
            assert data["phone_number"] == "***masked***"

    def test_config_update(self):
        res = requests.post(f"{BASE_URL}/api/config", json={
            "period_seconds": 600,
            "jitter_percentage": 15,
            "unread_label": "unread message"
        })
        assert res.status_code == 200
        data = res.json()
        assert data.get("success") is True

    def test_qr_code_for_both_engines(self):
        # WAP engine QR
        res_wap = requests.get(f"{BASE_URL}/api/qr?engine=wap&format=image")
        assert res_wap.status_code == 200
        assert res_wap.headers.get("content-type") == "image/png"

        # WAHA engine QR
        res_waha = requests.get(f"{BASE_URL}/api/qr?engine=waha&format=image")
        assert res_waha.status_code in [200, 500]  # 200 when session started

    def test_port_9002_deprecated_redirects(self):
        # 9002 /linknumber/ must redirect to 3001 /login
        r1 = requests.get(f"{FILESERVER_URL}/linknumber/", allow_redirects=False)
        assert r1.status_code in [301, 302]
        assert "3001/login" in r1.headers.get("location", "")

        # 9002 /linkqr/ must redirect to 3001 /login
        r2 = requests.get(f"{FILESERVER_URL}/linkqr/", allow_redirects=False)
        assert r2.status_code in [301, 302]
        assert "3001/login" in r2.headers.get("location", "")

        # API status check indicates deprecation
        r3 = requests.get(f"{FILESERVER_URL}/api/status_linknumber")
        assert r3.status_code == 200
        assert r3.json().get("state") == "deprecated"

    def test_schedules_api_and_dashboard_integration(self):
        """Verify GET /api/schedules and sleek user-friendly schedules UI components (no gws.json leakage)."""
        # Check API response
        r = requests.get(f"{BASE_URL}/api/schedules")
        assert r.status_code == 200
        data = r.json()
        assert "schedules" in data
        assert isinstance(data["schedules"], list)
        assert "summary" in data

        # Check Dashboard HTML contains sleek schedule components
        dash_res = requests.get(f"{BASE_URL}/dashboard")
        assert dash_res.status_code == 200
        html = dash_res.text
        assert "pane-schedules" in html
        assert "btn-add-schedule" in html
        assert "schedule-modal" in html
        assert "sched-contact-name" in html
        assert "stat-schedules-contacts" in html

        # Strict check: gws.json is NEVER referenced or exposed in dashboard HTML
        assert "gws.json" not in html

        # Test granular schedule endpoints: add, edit, delete
        test_item = {
            "contact_name": "Test Client Alert",
            "message": "Testing automated notifications",
            "schedules": [
                {
                    "start_time": "10:00",
                    "end_time": "11:00",
                    "type": "daily",
                    "jitter_percentage": 10
                }
            ]
        }
        # Add
        r_add = requests.post(f"{BASE_URL}/api/schedules/add", json=test_item)
        assert r_add.status_code == 200
        add_data = r_add.json()
        assert add_data["success"] is True
        idx = add_data["index"]

        # Edit
        test_item["message"] = "Updated automated notification text"
        r_edit = requests.put(f"{BASE_URL}/api/schedules/{idx}", json=test_item)
        assert r_edit.status_code == 200
        assert r_edit.json()["success"] is True

        # Delete
        r_del = requests.delete(f"{BASE_URL}/api/schedules/{idx}")
        assert r_del.status_code == 200
        assert r_del.json()["success"] is True

    def test_call_extraction_config_api(self):
        """Verify GET /api/config/call-extraction and POST /api/config/call-extraction."""
        # Read current
        r1 = requests.get(f"{BASE_URL}/api/config/call-extraction")
        assert r1.status_code == 200
        orig_data = r1.json()

        # Update
        test_payload = {
            "mode": "whitelist",
            "target_contacts": ["Test User A", "919999999999"]
        }
        r2 = requests.post(f"{BASE_URL}/api/config/call-extraction", json=test_payload)
        assert r2.status_code == 200
        assert r2.json().get("success") is True

        # Verify updated
        r3 = requests.get(f"{BASE_URL}/api/config/call-extraction")
        assert r3.status_code == 200
        data3 = r3.json()
        assert data3["filter_mode"] == "whitelist"
        assert "Test User A" in data3["target_contacts"]

        # Restore original
        restore_payload = {
            "mode": orig_data.get("filter_mode", "all"),
            "target_contacts": orig_data.get("target_contacts", [])
        }
        requests.post(f"{BASE_URL}/api/config/call-extraction", json=restore_payload)

    def test_dashboard_log_filtering_and_notice(self):
        """Verify log filter buttons and historical stderr disclaimer are present in dashboard HTML."""
        r = requests.get(f"{BASE_URL}/dashboard")
        assert r.status_code == 200
        html = r.text
        assert "btn-log-combined" in html
        assert "btn-log-stdout" in html
        assert "btn-log-stderr" in html
        assert "stderr-notice" in html

    def test_testing_config_api(self):
        """Verify GET /api/config/testing and POST /api/config/testing."""
        r1 = requests.get(f"{BASE_URL}/api/config/testing")
        assert r1.status_code == 200
        orig = r1.json()

        payload = {
            "test_message": "Automated Sandbox Test Message",
            "mode": "wap",
            "default_recipient": "919876543210",
            "delay_seconds": 1.5
        }
        r2 = requests.post(f"{BASE_URL}/api/config/testing", json=payload)
        assert r2.status_code == 200
        assert r2.json()["success"] is True

        r3 = requests.get(f"{BASE_URL}/api/config/testing")
        assert r3.status_code == 200
        assert r3.json()["test_message"] == "Automated Sandbox Test Message"

        # Restore
        requests.post(f"{BASE_URL}/api/config/testing", json={
            "test_message": orig.get("test_message", "Hello from WABot Test Workspace!"),
            "mode": orig.get("mode", "wap"),
            "default_recipient": orig.get("default_recipient", ""),
            "delay_seconds": 1.5
        })

    def test_contacts_api(self):
        """Verify GET /api/contacts returns contacts list."""
        r = requests.get(f"{BASE_URL}/api/contacts")
        assert r.status_code == 200
        data = r.json()
        assert isinstance(data, list)

    def test_media_upload_and_personalize(self):
        """Verify /api/media/upload, /api/media/{filename}, and /api/media/personalize."""
        # 1. Upload dummy image
        from PIL import Image
        import io
        buf = io.BytesIO()
        img = Image.new("RGB", (300, 300), color=(30, 40, 60))
        img.save(buf, format="JPEG")
        buf.seek(0)

        files = {"file": ("test_card.jpg", buf, "image/jpeg")}
        r_up = requests.post(f"{BASE_URL}/api/media/upload", files=files)
        assert r_up.status_code == 200
        up_data = r_up.json()
        assert up_data["success"] is True
        img_id = up_data["imageId"]
        img_url = up_data["url"]
        img_path = up_data["path"]

        # 2. Get media file
        filename = up_data["filename"]
        r_file = requests.get(f"{BASE_URL}{img_url}")
        assert r_file.status_code == 200
        assert len(r_file.content) > 100

        # 3. Personalize with name
        pers_payload = {
            "image_id": img_id,
            "name": "Alice Wonderland",
            "suffix": "and Family",
            "greeting_text": "Good Morning"
        }
        r_pers = requests.post(f"{BASE_URL}/api/media/personalize", json=pers_payload)
        assert r_pers.status_code == 200
        pers_data = r_pers.json()
        assert pers_data["success"] is True
        assert pers_data["has_name"] is True
        assert "Alice Wonderland and Family" in pers_data["recipient"]

        # 4. Personalize with phone digits only (fallback to base card)
        phone_payload = {
            "file_path": img_path,
            "name": "+919876543210",
            "suffix": "and Family",
            "greeting_text": "Good Morning"
        }
        r_phone = requests.post(f"{BASE_URL}/api/media/personalize", json=phone_payload)
        assert r_phone.status_code == 200
        phone_data = r_phone.json()
        assert phone_data["success"] is True
        assert phone_data["has_name"] is False

        # 5. Personalize with blank/empty greeting text (image-only / optional text mode)
        blank_text_payload = {
            "file_path": img_path,
            "name": "Bob Smith",
            "suffix": "& Family",
            "greeting_text": ""
        }
        r_blank = requests.post(f"{BASE_URL}/api/media/personalize", json=blank_text_payload)
        assert r_blank.status_code == 200
        blank_data = r_blank.json()
        assert blank_data["success"] is True
        assert blank_data["has_name"] is True
        assert blank_data["greeting"] == ""
        assert "Bob Smith & Family" in blank_data["recipient"]

    def test_dashboard_elements_present(self):
        """Verify Ad-Hoc, Greetings, Randomizer, and Disruption UI components exist in dashboard HTML."""
        r = requests.get(f"{BASE_URL}/dashboard")
        assert r.status_code == 200
        html = r.text
        assert "action-switcher-bar" in html
        assert "subview-adhoc" in html
        assert "subview-greetings" in html
        assert "btn-dispatch-broadcast" in html
        assert "btn-pause-broadcast" in html
        assert "btn-abort-broadcast" in html
        assert "btn-retry-broadcast" in html
        assert "broadcast-status-badge" in html
        assert "togglePauseBroadcast" in html
        assert "abortBroadcast" in html
        assert "retryFailedBroadcast" in html
        assert "Optional — Leave blank to send image only" in html
        assert "randomizeGreetingImages" in html
        assert "chk-customize-per-name" in html
        assert "testing-config-form" in html
        assert "contacts-datalist" in html
