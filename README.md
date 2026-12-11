# WAP (WhatsApp Playwright Framework API & Control Center)

> **What-You-See-Is-What-You-Test (WYSIWYT) Administration, Automation & Control Engine for WhatsApp Web**

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Python 3.10+](https://img.shields.io/badge/python-3.10+-blue.svg)](https://www.python.org/downloads/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.100+-009688.svg)](https://fastapi.tiangolo.com)
[![Playwright](https://img.shields.io/badge/playwright-1.40+-green.svg)](https://playwright.dev)

WAP is a containerized, browser-backed REST API and web administration suite for WhatsApp Web built with **Playwright** and **FastAPI**. It is engineered as a visual, *"What-You-See-Is-What-You-Test"* companion and alternative to binary socket engines, giving administrators full visual proofing, historical call extraction, automated media maintenance, and an intelligent broadcast suite.

---

## 🌟 Key Capabilities

### 1. 📞 Historical Call Log Auditing (WAP Exclusive)
* Extracts historical call records directly from WhatsApp Web's visual Calls tab:
  * **Dialed / caller contact names** and phone numbers (when unsaved digits appear).
  * Direction (`incoming`, `outgoing`) and media type (`audio`, `video`).
  * Status classifications: `answered` vs `missed` (`0s (Missed)` vs `"Not Available (Web Companion)"`).
  * Built-in `warnings` & `explanation` metadata clarifying WhatsApp Web's companion sync boundary (toggleable via `?removeWarnings=true`).
* Configurable call extraction modes: `all` or `whitelist` contact targeting (`GET` & `POST /api/config/call-extraction`).

### 2. 🎁 Greetings & Multi-Recipient Sequential Broadcast
* **Email-Style Recipient Chips**: Quick multi-contact selection with instant autocomplete search.
* **Optional / Blank Captions**: Supports image-only greetings without forcing text, or message templates with dynamic `{name}` interpolation.
* **Balanced Image Randomizer & Shuffler**: Uses uniform Fisher-Yates distribution to evenly distribute $N$ images across $M$ contacts (e.g., 5 cards across 10 contacts = exactly 2 contacts per card).
* **AI Magic Card Generation**: Generate thematic greeting cards with zero API keys required (powered by Flux via Pollinations.ai with fallback models). Includes one-click festive tag recommendations.
* **Dynamic Name Personalization (`/api/media/personalize`)**:
  * Renders contact names onto images with frosted glass plates and golden calligraphy.
  * Configurable honorific suffixes (`"and Family"`, `"& Family"`, `"et al."`, `"Ji"`, or `"None"`).
  * Contacts without names automatically receive clean, unbranded generic greeting cards.
* **Resilient Disruption Handling**:
  * **Pause & Resume**: Pause mid-broadcast cleanly without interrupting active messages.
  * **Safe Abort**: Stop remaining dispatches at any moment.
  * **Retry Failed / Remaining**: Re-dispatches only unsent or failed contacts; already-delivered contacts never receive duplicate greetings.
  * Real-time status badges per recipient (`⏳ Pending`, `🚀 Sending...`, `✅ Delivered`, `❌ Failed`).

### 3. 🖥️ Unified Web Control Center & Dashboard (Port 3001)
* Consolidated single pane of glass for all administrative workflows:
  * **Live Viewport Proofing**: Real-time headless browser captures (`GET /api/screenshot`).
  * **Dual Engine Switching**: Seamlessly toggle between WAP and WAHA with confirmation dialogs and auto-redirecting login tabs.
  * **Supervisor Process Orchestration**: Monitor background daemon state (`RUNNING`, `STOPPED`), PID, and uptime, with restart controls and auto-refreshing terminal logs.
  * **Visual Schedule Editor**: Interactive cards for adding, editing, and deleting scheduled jobs saved safely in `user_schedules.json` without exposing core configuration.
  * **Interactive API Docs**: Built-in Swagger UI at `/docs` and ReDoc at `/redoc`.

### 4. 🧹 Group Media Lifecycle Management
* Automatically scans group conversations and purges high-volume media (images, videos, attachments) older than a specified retention window (e.g. 24h, 48h, 7 days) to conserve disk space (`/api/maintenance/auto-clean-media`).

### 5. 💬 Native DOM Keystroke Emulation & Ad-Hoc Sandbox
* Types messages directly into WhatsApp Web's Lexical editor to emit genuine keyboard DOM events, minimizing anti-bot heuristics.
* Ad-hoc test message sandbox for testing delivery without triggering background schedules.

---

## 🆚 Why WAP alongside WAHA?

| Capability | WAHA (HTTP WebSocket API) | WAP (Playwright Visual Engine) |
| :--- | :--- | :--- |
| **Protocol Layer** | Multi-Device Binary WebSockets | Visual DOM via Playwright Chromium |
| **Historical Call Logs** | ❌ Not available over companion socket | ✅ Extracted from visual Calls tab & drawer |
| **Dialed Numbers & Duration**| ❌ Not exposed in WebSocket sync | ⚠️ Caller/time/video-vs-audio synced; missed = `0s`, answered duration unavailable on Web (`warnings` metadata explains) |
| **Visual Telemetry** | Viewport stream or screenshots | ✅ Native viewport capture (`/api/screenshot`) |
| **Group Media Auto-Purge** | Limited to message revokes | ✅ Dedicated DOM & API media scanner |
| **Greeting Card Personalization**| ❌ External service needed | ✅ Built-in PIL typography & AI generation |
| **Broadcast Flow Control** | Sequential raw loop | ✅ Pause, resume, abort, and retry unsent |

---

## 🚀 Quickstart

### Option A: Using Docker (Recommended)

1. **Clone the repository**:
   ```bash
   git clone https://github.com/hariseenivasan/wap.git
   cd wap
   ```

2. **Start the service**:
   ```bash
   docker-compose up -d
   ```

3. **Open the Control Center**:
   Open `http://localhost:3001/` in your browser.
   * View live QR code or generate an 8-character phone pairing code.
   * Scan or pair your phone under **WhatsApp > Linked Devices > Link a Device**.

4. **Verify Health**:
   ```bash
   curl http://localhost:3001/api/status
   ```

---

### Option B: Local Setup (Python 3.10+)

1. **Install dependencies**:
   ```bash
   python -m venv venv
   source venv/bin/activate
   pip install -r requirements.txt
   playwright install chromium
   ```

2. **Start the API Server & Control Center**:
   ```bash
   uvicorn src.server:app --host 0.0.0.0 --port 3001
   ```

3. **Explore Documentation**:
   * **Web Control Center**: `http://localhost:3001/`
   * **Interactive Swagger UI**: `http://localhost:3001/docs`
   * **ReDoc**: `http://localhost:3001/redoc`

---

## 📡 Core API Reference

### 1. Health, Session & Viewport

#### `GET /api/status`
Returns the operational health, browser engine, and authentication status.
```json
{
  "status": "WORKING",
  "engine": "playwright",
  "authenticated": true,
  "version": "1.1.0",
  "uptimeSeconds": 3600
}
```
*Possible Status Values*: `STARTING`, `SCAN_QR_CODE`, `WORKING`, `STOPPED`.

#### `GET /api/qr`
Retrieves the authentication QR code.
* **Query Parameters**: `format=image` (default PNG stream) or `format=json`.

#### `GET /api/screenshot`
Captures a live PNG screenshot of the internal browser viewport for visual verification.

---

### 2. Messaging & Media

#### `POST /api/sendText`
Sends a text message using native DOM keystroke emulation.
```json
{
  "chatId": "1234567890@c.us",
  "text": "Hello from WAP!"
}
```

#### `POST /api/sendImage`
Sends an image with an optional caption. If caption is omitted or empty, the image is dispatched cleanly without text.
```json
{
  "chatId": "1234567890@c.us",
  "file_path": "/path/to/image.jpg",
  "caption": "Optional greeting caption"
}
```

#### `POST /api/media/upload`
Uploads an image for greeting distribution or testing (`multipart/form-data`).

#### `POST /api/media/personalize`
Dynamically overlays a contact's name onto an image card with frosted glass typography:
```json
{
  "file_path": "/path/to/base_card.jpg",
  "name": "Jane Doe",
  "suffix": "and Family",
  "greeting_text": "Good Morning"
}
```
*Note*: If `greeting_text` is empty, the nameplate is centered prominently without forcing filler text.

#### `POST /api/media/generate-ai`
Generates thematic greeting cards on demand:
```json
{
  "prompt": "Diwali celebration, golden lamps, rangoli",
  "count": 3
}
```

---

### 3. Historical Call Extraction (WAP Exclusive)

#### `GET /api/calls`
Extracts historical calls from WhatsApp Web's visual interface.

> [!NOTE]
> **WhatsApp Web Multi-Device Companion Limitation**: WhatsApp synchronizes caller identity, call type (`audio`/`video`), direction, repeat count, and timestamp to WhatsApp Web, **but does not transmit talk-time duration timers from the primary phone**. Missed calls report `"0s (Missed)"` (`durationSeconds: 0`), while answered calls report `"Not Available (Web Companion)"` (`durationSeconds: null`, `durationAvailability: "UNAVAILABLE_ON_WEB"`).

* **Query Parameters**:
  * `limit` (int, default: 20): Maximum records to retrieve.
  * `includeDetails` (bool, default: true): Parses extended DOM call details.
  * `missedOnly` (bool, default: false): Filter to missed calls.
  * `type` (`audio` | `video`, optional): Filter by call media type.
  * `engine` (`wap` | `waha`, optional): Query engine-specific call support (`waha` returns `calls: []` with `CALL_HISTORY_UNAVAILABLE` warning).
  * `removeWarnings` (bool, default: false): Set `true` to omit `warnings` and `explanation` keys while keeping the JSON envelope object.
  * `format` (`envelope` | `raw`, default: `envelope`): Pass `raw` for a legacy bare JSON array `[...]`.
```json
{
  "engine": "wap",
  "count": 2,
  "calls": [
    {
      "id": "call_0_1793952100",
      "contactName": "Alex Carter",
      "phoneNumber": "+1 234 567 8900",
      "type": "video",
      "direction": "incoming",
      "status": "answered",
      "isMissed": false,
      "duration": "Not Available (Web Companion)",
      "durationSeconds": null,
      "durationAvailability": "UNAVAILABLE_ON_WEB",
      "timestamp": "Yesterday"
    }
  ],
  "warnings": [
    {
      "code": "CALL_DURATION_UNAVAILABLE_ON_WEB",
      "field": "durationSeconds",
      "affectedStatuses": ["answered"],
      "message": "WhatsApp Web multi-device companion protocol does not transmit talk-time duration timers from the primary phone."
    }
  ],
  "explanation": "WhatsApp Web is a multi-device companion client..."
}
```

#### `GET /api/config/call-extraction` & `POST /api/config/call-extraction`
Configures targeted extraction rules (`filter_mode`: `all`, `whitelist`, `blacklist`, target contacts, and limit).

---

### 4. Schedules Management

* `GET /api/schedules`: Lists all configured message schedules.
* `POST /api/schedules/add`: Appends a new schedule item.
* `PUT /api/schedules/{index}`: Updates an existing schedule.
* `DELETE /api/schedules/{index}`: Removes a schedule.
* `POST /api/schedules/save`: Saves schedule collection safely to `user_schedules.json`.

---

### 5. Group Media Maintenance

#### `POST /api/maintenance/auto-clean-media`
Scans group chats and deletes media attachments older than the threshold:
```json
{
  "chatId": "Project Updates Group",
  "olderThanHours": 48,
  "deleteForEveryone": false
}
```

---

## 🛠️ Standalone Admin Scripts

Three automation utilities are provided in `examples/`:
1. **Auto-Purge Group Media** (`examples/auto_clean_group_media.py`):
   ```bash
   python examples/auto_clean_group_media.py --group "Team Chat" --hours 48
   ```
2. **Export Call Logs to JSON** (`examples/export_call_logs.py`):
   ```bash
   python examples/export_call_logs.py --output calls.json --limit 50
   ```
3. **Auto-Greet Incoming Inquiries** (`examples/auto_greet.py`):
   ```bash
   python examples/auto_greet.py --interval 10
   ```

---

## ⚖️ License

MIT License. See [LICENSE](LICENSE) for details.

---

## 📊 Performance, Storage & GPU Acceleration Benchmark

Live container measurements gathered on Docker (`mcr.microsoft.com/playwright/python:v1.58.0-noble` vs `devlikeapro/waha:latest` on Ubuntu LXC):

| Metric / Dimension | WAP (Playwright Direct Web) | WAHA (`NOWEB` Baileys REST) |
|---|---|---|
| **Underlying Engine** | Headless Chromium + Playwright DOM Automation | Baileys WebSocket Protocol (`NOWEB`) |
| **Default Port** | `3001` (`GET /api/status/unified` monitors both) | `3000` / `3005` |
| **Docker Image Size** | **3.62 GB** (`v1.58.0-noble` base + Python deps + Chromium) | **4.15 GB** (`devlikeapro/waha:latest`) |
| **RAM Footprint (Active Docker)** | **~703 MiB** (~3.2% CPU under active WhatsApp Web session) | **~382 MiB** (~0.25% CPU) |
| **Session Disk Footprint** | **~882 MB** clean profile (grows to ~1.8 GB with Chromium cache) | **~29 MB** (`noweb` SQLite + auth store) |
| **GUI / Hardware GPU Acceleration** | **Optional** — runs cleanly headless on `--enable-unsafe-swiftshader` without `/dev/dri`; passing `/dev/dri/renderD128` reduces CPU during canvas/video rendering | **Not Required / N/A** (pure socket protocol, zero rendering) |
| **Visual Proofing (WYSIWYT)** | ✅ Full live viewport screenshot (`/api/screenshot`) | ❌ None (blind socket stream) |
| **Phone-Code Pairing & Auto-Heal** | ✅ Native 8-char code + background WAHA health watchdog | ✅ Supported via `/api/{session}/auth/request-code` |
| **WhatsApp Web Banning Risk** | 🟢 Lowest (standard Chromium desktop WhatsApp Web) | 🟡 Moderate (reverse-engineered WebSocket protocol) |

### GUI Acceleration Architecture Note
* **WAP (Playwright Chromium):** Hardware GPU acceleration (`/dev/dri`) is **not required**. Headless Chromium operates smoothly inside unprivileged Linux/Docker containers using software rasterization (`--enable-unsafe-swiftshader`) at ~3% idle CPU. If host `/dev/dri/renderD128` is available and passed through, Chromium VA-API offloads canvas/video decoding.
* **Android Companion Containers (e.g., Waydroid):** Unlike WAP, Waydroid **requires** hardware OpenGL ES acceleration (`/dev/dri`) plus host kernel `binder_linux` modules (~3 GB RAM, ~4.5 GB AOSP disk), yet still cannot display phone-handled call durations in Companion Mode and triggers Play Integrity risks if used as Primary.

### Remote / Split-Host Deployment & Session Isolation
WAP can run containerized on a dedicated backend host (`<BACKEND_HOST>:3001`) alongside WAHA (`<BACKEND_HOST>:3005`) while lightweight scheduler clients run on a separate node:
- Set `WAHA_URL`, `WAP_URL`, and `SUPERVISOR_URL` in `.env` (loaded by `docker-compose.yml` with `network_mode: host` and `shm_size: '1gb'` for Chromium stability).
- Both engines can remain linked concurrently on the same WhatsApp account (WhatsApp allows up to 4 linked companion devices) and monitored side-by-side from port `3001` via `GET /api/status/unified`.


---

### 6. Unified Control, Diagnostics & Supervisor APIs

| Method | Endpoint | Description |
| :--- | :--- | :--- |
| `GET` | `/api/status/unified` | Aggregated health pane monitoring both WAP (`:3001`) and WAHA (`:3005`/`3000`) plus `overall` state (`HEALTHY`/`DEGRADED`/`OFFLINE`). |
| `POST` | `/api/waha/restart` | Stops and restarts the `default` WAHA session to recover from `FAILED` or WebSocket stalls. |
| `POST` | `/api/engine/switch` | Switches the active default engine (`wap` or `waha`) in config and returns engine login URLs. |
| `GET` | `/api/benchmark` | Live latency, memory, CPU, and auth comparison across `wap`, `waha`, `wap_go`, and `wap_rust`. |
| `GET` | `/api/supervisor/services` | Lists all Supervisor-managed processes (via `SUPERVISOR_URL`) alongside WAP status. |
| `GET` / `POST` | `/api/supervisor/process/{name}/status` / `{action}` | Inspect or control (`start`, `stop`, `restart`) supervised scheduler services. |
| `GET` | `/api/supervisor/process/{name}/logs` | Tails stdout/stderr logs from Supervisor XML-RPC or local log fallback. |
| `GET` / `POST` | `/api/config/call-extraction` & `/api/config/testing` | Manage call filter settings (`all`/`whitelist`, `max_calls`) and sandbox test defaults. |

---

## Automated Test Suite (Positive, Negative & Dual-Engine)

The test suite in `tests/` verifies positive workflows, boundary & Pydantic validation failures (`400`, `404`, `422`), security path-traversal/PII masking guards, non-destructive nonexistent-target handling, and live dual-engine parity without sending unsolicited WhatsApp messages or leaving mutated state:

| Test File | Coverage |
| :--- | :--- |
| `tests/test_supervisor_and_dashboard.py` | UI routes (`/`, `/dashboard`, `/login`), Supervisor status/logs, config & schedule CRUD, call extraction & testing configs, media upload/serve/personalization, and `:9002` login redirects. |
| `tests/test_waha_compatibility.py` | Core `/api/status`, `/api/status/unified`, `/api/waha/restart`, `/api/qr`, `/api/screenshot`, `/api/chats`, `/api/calls` envelope/warnings/raw/WAHA parity, and `422` validations. |
| `tests/test_wap_exhaustive.py` | Full route matrix across UI, OpenAPI schema, PII masking, config/engine/schedule boundary errors (`400`/`404`/`422`) with clean rollback, Supervisor negative paths, 4-engine benchmark schema, auth & QR negatives, media path traversal checks, and safe non-existent contact/chat/group checks across `/api/sendText`, `/api/sendImage`, `/api/chats/*/messages`, `/api/calls` filters, and `/api/maintenance/auto-clean-media`. |

### Running Tests

```bash
# Against local instance (default http://127.0.0.1:3001 & http://127.0.0.1:3005)
pytest tests -v

# Against remote Docker backend host from a client machine
NO_PROXY="localhost,127.0.0.1,<CLIENT_HOST>,<BACKEND_HOST>" \
WAP_URL="http://<BACKEND_HOST>:3001" \
WAHA_URL="http://<BACKEND_HOST>:3005" \
FILESERVER_URL="http://<CLIENT_HOST>:9002" \
pytest tests -v
```

---

## Architecture & AI Context Reference

For detailed internals—concurrency locking, remote config/schedule synchronization, Docker environment variables, and public zero-leakage hygiene rules—see [context.md](context.md).
