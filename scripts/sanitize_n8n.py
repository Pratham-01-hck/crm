"""Turn raw `n8n export:workflow --separate` files into clean, committable ones.

    python scripts/sanitize_n8n.py <export-dir> n8n/workflows

Keeps workflow IDs (so WF1 -> WF2 -> WF3 and the error handler still find each
other after import), points CRM calls at http://app:8000 (the server network),
replaces the Google Sheet ID with a placeholder, and drops run state, pinned
data and sharing info. Credentials stay as references (id + name), never values.
"""

import json
import os
import re
import sys
from pathlib import Path

WORKFLOWS = {
    "Dbk5zBg4HxlejSEf": "wf1-lead-intake.json",
    "zQzzXWN2F2VAO2qf": "wf2-lead-qualification.json",
    "gaZKIvM3vHuvmN4m": "wf3-lead-assignment.json",
    "ykQRGCt6VEln2r6o": "lead-error-handler.json",
    "6SwCNapAVtZNoj0K": "wf0-lead-import-from-sheet.json",
}
# Your real import sheet ID (read by WF0) and its tab gid are passed in, never
# stored here:  CRM_IMPORT_SHEET_ID=... CRM_IMPORT_SHEET_GID=... python scripts/sanitize_n8n.py ...
IMPORT_SHEET = os.environ.get("CRM_IMPORT_SHEET_ID", "")
IMPORT_GID = os.environ.get("CRM_IMPORT_SHEET_GID", "")
KEEP = ("id", "name", "description", "nodes", "connections", "settings")
SHEET_ID = re.compile(r"1[A-Za-z0-9_-]{40,}")


def clean(raw):
    wf = {k: raw[k] for k in KEEP if k in raw}
    wf["active"] = False
    wf["settings"].pop("availableInMCP", None)
    text = json.dumps(wf, ensure_ascii=False, indent=2)
    text = text.replace(
        "CRM address: http://host.docker.internal:8000 (change to http://app:8000 on the server).",
        "CRM address: http://app:8000 (the app container on the server's Docker network).",
    )
    text = text.replace("http://host.docker.internal:8000", "http://app:8000")
    if IMPORT_SHEET:
        text = text.replace(IMPORT_SHEET, "YOUR_IMPORT_SHEET_ID")
    if IMPORT_GID:
        # WF0 picks its tab by name, so a freshly created sheet works without a gid.
        text = text.replace(
            f'"mode": "list",\n          "value": "{IMPORT_GID}",\n          "cachedResultName": "leads"',
            '"mode": "name",\n          "value": "leads"',
        )
    text = SHEET_ID.sub("YOUR_GOOGLE_SHEET_ID", text)
    return text + "\n"


def main(src, dest):
    dest = Path(dest)
    dest.mkdir(parents=True, exist_ok=True)
    for wid, name in WORKFLOWS.items():
        raw = json.loads((Path(src) / f"{wid}.json").read_text(encoding="utf-8"))
        (dest / name).write_text(clean(raw), encoding="utf-8", newline="\n")
        print(f"{raw['name']:28} -> {dest / name}")


if __name__ == "__main__":
    main(*sys.argv[1:3])
