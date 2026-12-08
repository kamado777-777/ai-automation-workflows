#!/usr/bin/env python3
"""Sanitize an n8n workflow export before committing it to a public repo.

Removes / replaces:
  - pinData, staticData, meta.instanceId, versionId, top-level id, shared, triggerCount
  - node credentials (n8n asks to pick a credential on import)
  - settings.errorWorkflow (instance-specific ID)
  - Telegram chatId, Google Sheets documentId, cachedResultUrl / cachedResultName
  - webhookId (replaced with a deterministic placeholder)
  - the address of the n8n instance on Railway
  - Uspacy incoming-webhook URLs (the token is a full API key) and the Uspacy space domain
Then scans the result for things that look like secrets and exits 1 if any are found.

Usage:
  python scripts/sanitize_workflow.py raw-exports/my.raw.json 01-ai-lead-qualifier/workflow.json
  python scripts/sanitize_workflow.py 01-ai-lead-qualifier/workflow.json          # in place
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

TOP_LEVEL_DROP = {"id", "versionId", "pinData", "staticData", "shared", "triggerCount", "active", "isArchived"}
PARAM_PLACEHOLDERS = {
    "chatId": "REPLACE_WITH_CHAT_ID",
    "documentId": "REPLACE_WITH_SPREADSHEET_ID",
    "spreadsheetId": "REPLACE_WITH_SPREADSHEET_ID",
    "calendarId": "REPLACE_WITH_CALENDAR_ID",
    "baseId": "REPLACE_WITH_BASE_ID",
}
PARAM_DROP = {"cachedResultUrl", "cachedResultName"}
INSTANCE_URL = re.compile(r"https://[a-z0-9-]+\.up\.railway\.app")
USPACY_WEBHOOK = re.compile(r"https://[a-z0-9-]+\.uspacy\.ua/company/v1/incoming_webhooks/run/[A-Za-z0-9_-]+")
USPACY_SPACE = re.compile(r"https://[a-z0-9-]+\.uspacy\.ua")  # lowercase only, so YOUR_SPACE is never matched

SECRET_PATTERNS = {
    "Telegram bot token": re.compile(r"\b\d{8,10}:[A-Za-z0-9_-]{35}\b"),
    "OpenAI key": re.compile(r"\bsk-[A-Za-z0-9_-]{20,}"),
    "Google API key": re.compile(r"\bAIza[0-9A-Za-z_-]{35}\b"),
    "Bearer token": re.compile(r"Bearer\s+[A-Za-z0-9._-]{20,}"),
    "Telegram chat id": re.compile(r"(?<![\w-])-100\d{8,13}(?!\d)"),
    "Google Sheet URL": re.compile(r"docs\.google\.com/spreadsheets/d/[A-Za-z0-9_-]{20,}"),
    "Uspacy webhook token": re.compile(r"incoming_webhooks/run/(?!REPLACE_WITH_)[A-Za-z0-9_-]{16,}"),
}


def clean_params(obj, path=""):
    """Recursively replace instance-specific IDs inside node parameters."""
    if isinstance(obj, dict):
        out = {}
        for key, val in obj.items():
            if key in PARAM_DROP:
                continue
            if key in PARAM_PLACEHOLDERS:
                placeholder = PARAM_PLACEHOLDERS[key]
                current = val.get("value") if isinstance(val, dict) else val
                if isinstance(current, str) and current.startswith("REPLACE_WITH_"):
                    out[key] = clean_params(val, f"{path}.{key}")  # already a placeholder
                elif isinstance(val, dict) and "__rl" in val:  # resource locator
                    out[key] = {"__rl": True, "mode": "id", "value": placeholder}
                elif isinstance(val, str) and val.startswith("={{"):
                    out[key] = val  # expressions are not secrets — keep them
                else:
                    out[key] = placeholder
                continue
            out[key] = clean_params(val, f"{path}.{key}")
        return out
    if isinstance(obj, list):
        return [clean_params(v, path) for v in obj]
    if isinstance(obj, str):
        obj = INSTANCE_URL.sub("https://REPLACE_WITH_N8N_HOST", obj)
        obj = USPACY_WEBHOOK.sub(
            "https://YOUR_SPACE.uspacy.ua/company/v1/incoming_webhooks/run/REPLACE_WITH_WEBHOOK_TOKEN", obj)
        return USPACY_SPACE.sub("https://YOUR_SPACE.uspacy.ua", obj)
    return obj


def sanitize(wf: dict) -> dict:
    wf = {k: v for k, v in wf.items() if k not in TOP_LEVEL_DROP}
    wf["pinData"] = {}

    meta = wf.get("meta")
    if isinstance(meta, dict):
        meta.pop("instanceId", None)
        if not meta:
            wf.pop("meta")

    settings = wf.get("settings") or {}
    settings.pop("errorWorkflow", None)
    wf["settings"] = settings

    for i, node in enumerate(wf.get("nodes", []), start=1):
        node.pop("credentials", None)
        if "webhookId" in node:
            node["webhookId"] = f"00000000-0000-4000-8000-{i:012d}"
        node["parameters"] = clean_params(node.get("parameters", {}))

    # tags carry instance IDs; keep only names
    if isinstance(wf.get("tags"), list):
        wf["tags"] = [{"name": t["name"]} for t in wf["tags"] if isinstance(t, dict) and "name" in t]
    return wf


def scan_for_secrets(text: str) -> list[str]:
    hits = []
    for label, pattern in SECRET_PATTERNS.items():
        for m in pattern.finditer(text):
            hits.append(f"{label}: {m.group(0)[:12]}…")
    return hits


def main() -> int:
    if len(sys.argv) not in (2, 3):
        print(__doc__)
        return 2
    src = Path(sys.argv[1])
    dst = Path(sys.argv[2]) if len(sys.argv) == 3 else src

    wf = sanitize(json.loads(src.read_text(encoding="utf-8")))
    text = json.dumps(wf, ensure_ascii=False, indent=2) + "\n"

    hits = scan_for_secrets(text)
    if hits:
        print(f"[!] {src}: possible secrets left, NOT written:")
        for h in hits:
            print("    -", h)
        return 1

    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_text(text, encoding="utf-8")
    print(f"[ok] {src} -> {dst} ({len(wf.get('nodes', []))} nodes, no secrets found)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
