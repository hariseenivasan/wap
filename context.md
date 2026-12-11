# WAP — Architecture & AI Context Reference

## 1. Project Overview

**WAP (WhatsApp Playwright Framework)** is a browser-backed FastAPI REST gateway and unified Web Control Center (**port 3001**) for WhatsApp Web automation (`WYSIWYT` — *What You See Is What You Test*). Unlike reverse-engineered WebSocket protocol bridges, WAP drives a real Chromium context via Playwright (`playwright==1.58.0`) with a persistent user profile and exposes REST endpoints plus a single-pane-of-glass dashboard capable of monitoring and orchestrating both WAP (`:3001`) and an optional external WAHA container (`NOWEB` engine, default `:3005` or `:3000`).

---

## 2. Repository Structure

```text
wap/
├── Dockerfile                  # Python 3.12 slim + Playwright Chromium runtime
├── Dockerfile.debian           # Debian-based alternate Playwright container build
├── docker-compose.yml          # Host-network compose (shm_size: 1gb, volumes, env vars)
├── requirements.txt            # FastAPI, Uvicorn, Playwright 1.58.0, Pillow, requests, etc.
├── README.md                   # Public API documentation, benchmarks, and split-host guide
├── context.md                  # This architectural context document
├── assets/                     # Bundled fonts (e.g., GreatVibes-Regular.ttf) for card rendering
├── examples/                   # Sample API client scripts
├── uploads/                    # Uploaded & personalized greeting card media (/api/media/{filename})
├── userdata/                   # Persistent Chromium browser profile (mount cleanly; avoid lock leaks)
├── run_daemon.sh / start_wap.sh# Local process entrypoints
├── wap.conf                    # Sample Supervisor program config template
├── src/
│   ├── __init__.py
│   ├── server.py               # FastAPI server, Pydantic schemas, WAHA watchdog, unified APIs
│   ├── browser_manager.py      # Async Playwright lifecycle, asyncio.Lock concurrency & DOM helpers
│   ├── dashboard.html          # Unified Web Control Center SPA (dual-engine status, schedules, calls, testing)
│   └── login.html              # Dedicated QR & 8-character phone-number pairing view
└── tests/
    ├── test_supervisor_and_dashboard.py  # Dashboard HTML, config, schedules, media & redirect checks
    ├── test_waha_compatibility.py        # Dual-engine WAHA/WAP compatibility, /api/calls & watchdog routes
    └── test_wap_exhaustive.py            # Positive, negative (400/404/422), security & filter matrix
```

---

## 3. Core Architecture & Concurrency Model

### 3.1 FastAPI Backend (`src/server.py`)

- **Shared Runtime Configuration**: Reads and writes `config.json` (`WABOT_CONFIG_PATH`) and `user_schedules.json` (`WABOT_SCHEDULES_PATH`). When running on a remote backend host, downstream scheduler clients sync runtime fields (`engine`, `defaults`, `call_extraction`, `testing`) and schedules from WAP over HTTP while retaining local secrets (`gws.json`) and endpoint URLs locally.
- **Security & Secret Masking**: `GET /api/config` masks `phone_number` (`"***masked***"`) and replaces `auth` details with `{"configured": <bool>}`. `GET /api/media/{filename}` strips directory components via `os.path.basename` before serving from `UPLOADS_DIR`.
- **Single-Pane-of-Glass Status & WAHA Auto-Healing Watchdog**:
  - `GET /api/status/unified` aggregates live WAP authentication (`browser.update_status_check()`) and WAHA session health (`{WAHA_URL}/api/sessions/default`), returning `overall` (`HEALTHY`, `DEGRADED`, or `OFFLINE`).
  - A background FastAPI startup task polls WAHA every 60 seconds and triggers recovery (`stop` -> `start`) if WAHA transitions into `FAILED`, `STOPPED`, or `STARTING`.
  - `POST /api/waha/restart` exposes manual recovery (`stop` -> `start` -> status check).
- **Multi-Engine Switching**: `POST /api/engine/switch` updates active `engine` (`wap` or `waha`) in `config.json` and returns engine-specific login URLs without tearing down either session.

### 3.2 Browser Manager (`src/browser_manager.py`)

- **Serialized Page Access**: An `asyncio.Lock` guards every Chromium interaction so concurrent REST requests (`send_text`, `send_image`, `get_calls`, `get_chats`, `get_messages`, `get_qr_screenshot`, `request_pairing_code`, `clean_group_media`) never race against navigation or search bar state.
- **Split Browser vs. Scheduler**: WAP owns the WhatsApp Web browser profile cleanly on the WAP host; remote scheduler daemons communicate strictly via HTTP APIs (`POST /api/sendText`, `GET /api/chats`, etc.) instead of launching competing Chromium instances.

---

## 4. Historical Call Extraction & Companion Limitation Contract

Unlike WebSocket-only engines such as WAHA `NOWEB` (which do not expose historical call logs), WAP navigates the visual Calls tab DOM (`get_calls`) to extract contact names/numbers, direction, audio/video classification, timestamps, and missed status.

### WhatsApp Web Companion Restriction (`CALL_DURATION_UNAVAILABLE_ON_WEB`)

WhatsApp Web is a multi-device companion client that **does not receive talk-time duration timers** for answered calls from the primary smartphone:
- **Answered calls** return `"durationSeconds": null` (and omit misleading duration strings).
- **Missed calls** return `"durationSeconds": 0`.
- `GET /api/calls` defaults to `format=envelope`, wrapping `{"engine", "count", "calls", "warnings", "explanation"}` (`CALL_DURATION_EXPLANATION` for `wap`, `WAHA_CALLS_EXPLANATION` for `waha`).
- Query flags:
  - `removeWarnings=true` omits `warnings` and `explanation` while keeping the envelope structure.
  - `format=raw` returns the bare JSON array of calls (backward-compatible legacy clients).
  - `engine=wap|waha`, `type=audio|video`, `missedOnly=true|false`, `contact=<filter>`, `limit=<int>`.

---

## 5. Containerization & Split-Host Deployment Environment Variables

`docker-compose.yml` runs the FastAPI + Playwright image (`Python 3.12` slim, `--network=host` equivalent `network_mode: host`, `shm_size: '1gb'`) so `127.0.0.1` inside the container resolves host-local services such as WAHA when co-located.

| Variable | Default | Purpose |
| :--- | :--- | :--- |
| `PORT` | `3001` | FastAPI listen port |
| `USER_DATA_DIR` | `/app/userdata` | Persistent Chromium profile directory |
| `UPLOADS_DIR` | `/app/uploads` | Directory for uploaded/personalized greeting images |
| `WABOT_CONFIG_PATH` | `../config/config.json` | Path to shared bot runtime config JSON |
| `WABOT_SCHEDULES_PATH` | `../config/user_schedules.json` | Path to shared message schedule JSON |
| `WAHA_URL` | `http://127.0.0.1:3005` (or `config.json` `waha_url`) | External WAHA base URL monitored on `/api/status/unified` |
| `SUPERVISOR_URL` | `http://127.0.0.1:9001/RPC2` | Optional XML-RPC URL for external scheduler Supervisor process |
| `WAP_GO_URL` / `WAP_RUST_URL` | `http://127.0.0.1:3002` / `3003` | Optional side-by-side benchmark targets on `/api/benchmark` |
| `HEADLESS` | `true` | Chromium headless toggle (uses SwiftShader software WebGL by default) |

### GUI Acceleration Note
Measured on container deployment (`shm_size: 1gb`): SwiftShader software rendering runs stably at **~703 MiB RAM** (`~3.62 GB` container image + `~882 MB` browser profile disk) for DOM automation without GPU passthrough. Hardware `/dev/dri` VA-API/OpenGL passthrough only yields minor benefits under rapid canvas/video scrolling and is not required for reliable REST automation.

---

## 6. Automated Testing Guidelines

- All tests live in `tests/` (`test_supervisor_and_dashboard.py`, `test_waha_compatibility.py`, `test_wap_exhaustive.py`) and parameterize target endpoints via `WAP_URL` (default `http://127.0.0.1:3001`) and `WAHA_URL` (default `http://127.0.0.1:3005`).
- Tests must bypass shell proxy env vars or be invoked with `NO_PROXY` for direct host/LAN targets.
- Destructive actions (sending messages to real contacts, mutating live schedules permanently, restarting the host scheduler daemon, or self-killing WAP during test runs) are strictly forbidden in automated test cases. Negative message/delete/clean tests target synthetic nonexistent identifiers and restore configuration snapshots in `finally` blocks.

---

## 7. Zero-Leakage Public Repository Policy

Before committing or pushing to the public `wap` repository:
- **Never commit** real names, personal phone numbers, Google credentials, OAuth tokens, real chat/call screenshots, browser `userdata/` cookies/LevelDB state, private LAN IPs, or local user home paths.
- Use `<BACKEND_HOST>`, `<CLIENT_HOST>`, `127.0.0.1`, or `/path/to/...` placeholders in all documentation, tests, and examples.
