#!/usr/bin/env python3
"""
Example: Export WhatsApp Call Logs with Duration & Dialed Numbers
Extracts recent incoming, outgoing, and missed calls from the Calls tab
via WAP and exports them to a JSON file.

Usage:
    python export_call_logs.py --output calls.json --limit 30

The WAP /api/calls endpoint returns an envelope by default:
    {
      "engine": "wap",
      "count": N,
      "calls": [...],
      "warnings": [{"code": "CALL_DURATION_UNAVAILABLE_ON_WEB", "message": "..."}],
      "explanation": "..."
    }

Pass --raw to request the legacy bare-list format instead:
    format=raw  →  [...]
"""
import argparse
import json
import sys
import os
import requests

WAP_URL = os.environ.get("WAP_URL", "http://localhost:3001")


def _unwrap_calls(data) -> list:
    """
    Accept either the envelope dict or a legacy bare list and return
    the flat list of call records.

    Envelope schema (top-level keys, as of Round 2 agreement):
        {"engine": "wap", "count": N, "calls": [...],
         "warnings": [{"code": "...", "message": "..."}],
         "explanation": "..."}

    removeWarnings=true omits "warnings" and "explanation" but keeps
    "engine", "count", and "calls".

    format=raw returns a bare list [...] for legacy clients.

    Warnings are read from top-level "warnings" first, falling back to
    "meta.warnings" for forward-compatibility with any transitional server builds.
    """
    if isinstance(data, list):
        return data
    if isinstance(data, dict):
        # Top-level warnings (canonical schema); fall back to nested meta
        warnings = data.get("warnings") or data.get("meta", {}).get("warnings", [])
        for w in warnings:
            print(f"[!] Warning [{w.get('code')}]: {w.get('message')}")
        explanation = data.get("explanation") or data.get("meta", {}).get("explanation", "")
        if explanation:
            print(f"[i] {explanation}")
        return data.get("calls", [])
    return []


def export_calls(
    output_file: str,
    limit: int = 30,
    missed_only: bool = False,
    call_type: str = None,
    raw: bool = False,
):
    print(f"[*] Querying WAP API at {WAP_URL} for call logs...")
    params = {
        "limit": limit,
        "includeDetails": True,
        "missedOnly": missed_only,
    }
    if call_type:
        params["type"] = call_type
    if raw:
        params["format"] = "raw"

    try:
        res = requests.get(f"{WAP_URL}/api/calls", params=params, timeout=45)
        res.raise_for_status()
        raw_data = res.json()
    except Exception as e:
        print(f"[!] Failed to fetch call logs: {e}")
        sys.exit(1)

    calls = _unwrap_calls(raw_data)

    print(f"[+] Retrieved {len(calls)} call records.")
    for c in calls[:5]:
        direction_icon = "📞" if c.get("type") == "audio" else "📹"
        status_flag = "❌ Missed" if c.get("isMissed") else "✅ Answered"
        print(
            f"  {direction_icon} {c.get('contactName')} "
            f"({c.get('phoneNumber') or 'N/A'}) - {status_flag} "
            f"| Duration: {c.get('duration')} | Time: {c.get('timestamp')}"
        )

    with open(output_file, "w", encoding="utf-8") as f:
        json.dump(calls, f, indent=2)

    print(f"[+] Call records exported successfully to: {output_file}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Export WhatsApp Call Logs via WAP")
    parser.add_argument(
        "--output", default="calls.json",
        help="Output file path (default: calls.json)"
    )
    parser.add_argument(
        "--limit", type=int, default=30,
        help="Maximum number of calls to retrieve (default: 30)"
    )
    parser.add_argument(
        "--missed-only", action="store_true",
        help="Filter to only missed calls"
    )
    parser.add_argument(
        "--type", choices=["audio", "video"],
        help="Filter by call type"
    )
    parser.add_argument(
        "--raw", action="store_true",
        help="Request legacy bare-list format instead of the default envelope"
    )
    args = parser.parse_args()

    export_calls(args.output, args.limit, args.missed_only, args.type, args.raw)
