"""Make a shareable copy of an n8n workflow download.

    python -I n8n/clean_workflow.py ~/Downloads/workflow.json
    python -I n8n/clean_workflow.py ~/Downloads/workflow.json --out n8n/uc-discovery-engine.json

What it removes
- API keys and tokens typed into nodes (e.g. the Your keys node, HTTP headers,
  keys inside URLs), replaced with PASTE_YOUR_..._HERE placeholders
- references to my saved n8n credentials (the keys themselves are never in an
  n8n export, but the file names them), so you pick your own
- Google Sheet links and IDs (use --keep-sheet-link to keep them)
- email addresses, pinned test data, the n8n instance ID and sharing details

Expressions such as {{ $('Your keys').first().json.serpapi_key }} are kept,
so the workflow still works once you paste your own keys.

It prints every change, then lists anything that still looks like a key so it
can be checked by hand. Keep the raw download outside the repo (or in n8n/raw/,
which git ignores).
"""
import argparse
import json
import re
import sys
from pathlib import Path

DEFAULT_OUT = Path(__file__).resolve().parent / "uc-discovery-engine.json"
SHEET_PLACEHOLDER = "PASTE_YOUR_GOOGLE_SHEET_LINK_HERE"

# field names whose literal value is a secret
SECRET_NAME = re.compile(
    r"(api[_\- ]?key|apikey|token|secret|password|bearer|authorization"
    r"|(^|[_\- ])key$|(^|[_\- ])auth$)", re.I)
SHEET_NAME = re.compile(r"(^|[_\- ])(sheet|spreadsheet)([_\- ]?(url|link|id))?$", re.I)

# secrets and personal details that can sit inside any text, code included
PATTERNS = [
    ("Google API key", re.compile(r"AIza[0-9A-Za-z_\-]{35}"), "REMOVED_GOOGLE_API_KEY"),
    ("Apify token", re.compile(r"apify_api_[0-9A-Za-z]{20,}"), "REMOVED_APIFY_TOKEN"),
    ("OpenAI-style key", re.compile(r"\bsk-[0-9A-Za-z_\-]{20,}"), "REMOVED_API_KEY"),
    ("GitHub token", re.compile(r"\bgh[pousr]_[0-9A-Za-z]{30,}"), "REMOVED_GITHUB_TOKEN"),
    ("JWT / n8n API key",
     re.compile(r"\beyJ[0-9A-Za-z_\-]{10,}\.[0-9A-Za-z_\-]{10,}\.[0-9A-Za-z_\-]{10,}"),
     "REMOVED_TOKEN"),
    ("Bearer token", re.compile(r"(?i)(bearer\s+)[0-9A-Za-z._\-]{20,}"), r"\1REMOVED_TOKEN"),
    ("64-character key (SerpApi style)", re.compile(r"\b[0-9a-f]{64}\b"), "REMOVED_API_KEY"),
    ("key inside a URL",
     re.compile(r"(?i)([?&](?:key|api_key|apikey|access_token|token)=)"
                r"(?!REMOVED_|PASTE_)[0-9A-Za-z_\-.~]{12,}"),
     r"\1REMOVED_API_KEY"),
    ("email address",
     re.compile(r"\b(?!you@example\.com\b)[A-Za-z0-9._%+\-]+@[A-Za-z0-9\-]+(?:\.[A-Za-z0-9\-]+)*\.[A-Za-z]{2,}\b"),
     "you@example.com"),
]
SHEET_LINK = re.compile(r"https://docs\.google\.com/spreadsheets/d/[0-9A-Za-z_\-]+[^\s\"'<>)\]]*")
LOOKS_LIKE_KEY = re.compile(r"\b(?=[A-Za-z0-9_]*\d)(?=[A-Za-z0-9_]*[A-Za-z])[A-Za-z0-9_]{32,}\b")

TOP_LEVEL_DROP = ["id", "versionId", "shared", "tags", "createdAt", "updatedAt", "triggerCount",
                  "isArchived", "homeProject", "ownedBy", "parentFolder", "activeVersionId"]


def is_expression(value):
    return isinstance(value, str) and value.startswith("=") and "{{" in value


def is_placeholder(value):
    return (not value) or value.startswith(("PASTE_", "REMOVED_", "YOUR_", "your-"))


def placeholder_for(name):
    return "PASTE_YOUR_" + re.sub(r"[^A-Za-z0-9]+", "_", name).strip("_").upper() + "_HERE"


class Cleaner:
    def __init__(self, keep_sheet_link):
        self.keep_sheet_link = keep_sheet_link
        self.changes = []

    def log(self, where, what):
        self.changes.append(f"{where}: {what}")

    # ---- text -------------------------------------------------------------
    def clean_text(self, text, where):
        for label, pattern, repl in PATTERNS:
            text, n = pattern.subn(repl, text)
            if n:
                self.log(where, f"removed {n} x {label}")
        if not self.keep_sheet_link:
            text, n = SHEET_LINK.subn(SHEET_PLACEHOLDER, text)
            if n:
                self.log(where, f"removed {n} x Google Sheet link")
        return text

    # ---- any JSON value -----------------------------------------------------
    def walk(self, value, where, key=None):
        if isinstance(value, dict):
            return self.walk_dict(value, where, key)
        if isinstance(value, list):
            return [self.walk(v, where, key) for v in value]
        if isinstance(value, str):
            return self.clean_text(value, where)
        return value

    def walk_dict(self, d, where, parent_key):
        # name/value pairs: Set node fields, HTTP query and header parameters
        if isinstance(d.get("name"), str) and "value" in d:
            name, val = d["name"], d["value"]
            if isinstance(val, str) and not is_expression(val) and not is_placeholder(val):
                if SECRET_NAME.search(name):
                    d = dict(d, value=placeholder_for(name))
                    self.log(where, f"blanked the value of '{name}'")
                elif SHEET_NAME.search(name) and not self.keep_sheet_link:
                    d = dict(d, value=SHEET_PLACEHOLDER)
                    self.log(where, f"blanked the value of '{name}'")
        # Google Sheets document picker (resource locator)
        if d.get("__rl") and parent_key == "documentId" and not self.keep_sheet_link:
            if not is_expression(d.get("value")) and not is_placeholder(str(d.get("value") or "")):
                d = {k: v for k, v in d.items() if not k.startswith("cachedResult")}
                d.update(mode="url", value=SHEET_PLACEHOLDER)
                self.log(where, "replaced the Google Sheet picked in the node")
        return {k: self.walk(v, where, k) for k, v in d.items()}

    # ---- workflow -----------------------------------------------------------
    def clean_workflow(self, wf):
        wf = dict(wf)
        for k in TOP_LEVEL_DROP:
            if k in wf:
                wf.pop(k)
        if wf.get("pinData"):
            self.log("workflow", f"removed pinned data from {len(wf['pinData'])} node(s)")
        wf["pinData"] = {}
        wf["active"] = False
        if wf.get("staticData"):
            self.log("workflow", "removed stored static data")
        wf["staticData"] = None
        if isinstance(wf.get("meta"), dict) and "instanceId" in wf["meta"]:
            wf["meta"] = {k: v for k, v in wf["meta"].items() if k != "instanceId"}
            self.log("workflow", "removed the n8n instance ID")
        if isinstance(wf.get("settings"), dict):
            for k in ("errorWorkflow", "callerIds"):
                if k in wf["settings"]:
                    wf["settings"] = {a: b for a, b in wf["settings"].items() if a != k}
                    self.log("workflow settings", f"removed {k}")

        nodes = []
        for node in wf.get("nodes", []):
            node = dict(node)
            where = f"node '{node.get('name', '?')}'"
            creds = node.pop("credentials", None) or {}
            # keep entries that point to nothing personal, e.g. n8n's managed AI credits
            # ({"id": null, "name": "", "__aiGatewayManaged": true})
            keep = {k: v for k, v in creds.items()
                    if isinstance(v, dict) and not v.get("id") and not v.get("name")}
            dropped = [k for k in creds if k not in keep]
            if keep:
                node["credentials"] = keep
            if dropped:
                self.log(where, "removed saved-credential link (" + ", ".join(dropped) + ")")
            node.pop("webhookId", None)
            node["parameters"] = self.walk(node.get("parameters", {}), where)
            nodes.append(node)
        wf["nodes"] = nodes
        if "name" in wf:
            wf["name"] = self.clean_text(wf["name"], "workflow name")
        return wf


def still_suspicious(text):
    hits = set()
    text = re.sub(r"https?://[^\s\"'?]+", " ", text)  # file names in public links are not keys
    for m in LOOKS_LIKE_KEY.finditer(text):
        s = m.group(0)
        if not s.startswith(("PASTE_YOUR_", "REMOVED_")):
            hits.add(s)
    return sorted(hits)


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("download", help="workflow JSON downloaded from n8n")
    ap.add_argument("--out", default=str(DEFAULT_OUT), help="where to write the clean copy")
    ap.add_argument("--keep-sheet-link", action="store_true",
                    help="keep Google Sheet links (only for a view-only template sheet)")
    args = ap.parse_args()

    src = Path(args.download).expanduser()
    data = json.loads(src.read_text(encoding="utf-8"))
    cleaner = Cleaner(args.keep_sheet_link)
    if isinstance(data, list):  # n8n CLI export of several workflows
        data = [cleaner.clean_workflow(wf) for wf in data]
    else:
        data = cleaner.clean_workflow(data)

    out = Path(args.out).expanduser()
    out.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(data, indent=2, ensure_ascii=False) + "\n"
    out.write_text(text, encoding="utf-8")

    print(f"Wrote {out}")
    print(f"\n{len(cleaner.changes)} change(s):")
    for c in cleaner.changes:
        print("  -", c)
    left = still_suspicious(text)
    if left:
        print("\nCheck these by hand before you commit (long codes that may be keys or IDs):")
        for s in left:
            print("  ?", s[:6] + "..." + s[-4:], f"({len(s)} characters)")
    else:
        print("\nNothing else that looks like a key was found.")


if __name__ == "__main__":
    sys.exit(main())
