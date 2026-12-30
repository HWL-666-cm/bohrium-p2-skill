#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Read-only environment check for bio-sample-errorbar.

Usage:
    python scripts/check_environment.py [--capability NAME ...]

Reads ../skill-dependencies.json, checks Python and matplotlib, and prints a
JSON report with status ready / needs_setup / partial / unavailable.
It never installs, logs in, writes files, or contacts the network.
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import re
import sys
from importlib import metadata
from pathlib import Path

VERSION_RE = re.compile(r"(\d+)(?:\.(\d+))?(?:\.(\d+))?")
MANIFEST = Path(__file__).resolve().parents[1] / "skill-dependencies.json"


def parse_version(value):
    match = VERSION_RE.search(str(value or ""))
    if not match:
        return None
    return tuple(int(part or 0) for part in match.groups())


def check_one(item):
    check_id = str(item.get("id", item.get("type", "check")))
    ctype = item.get("type")
    minimum = item.get("min_version")

    if ctype == "python":
        name = item.get("name")
        if name:
            if importlib.util.find_spec(str(name)) is None:
                return {"id": check_id, "status": "missing", "reason_code": "module_missing",
                        "detail": "Python package %s is not installed" % name}
            try:
                version = metadata.version(str(name))
            except Exception:
                version = None
            current = parse_version(version)
            required = parse_version(minimum)
            if current is not None and required is not None and current < required:
                return {"id": check_id, "status": "unavailable",
                        "reason_code": "version_incompatible",
                        "detail": "%s %s is older than %s" % (name, version, minimum)}
            return {"id": check_id, "status": "ready", "reason_code": "ok",
                    "detail": "%s %s" % (name, version or "installed")}
        current = tuple(sys.version_info[:3])
        required = parse_version(minimum)
        if required is not None and current < required:
            return {"id": check_id, "status": "unavailable",
                    "reason_code": "version_incompatible",
                    "detail": "Python %d.%d.%d is older than %s" % (current[0], current[1], current[2], minimum)}
        return {"id": check_id, "status": "ready", "reason_code": "ok",
                "detail": "Python %d.%d.%d" % current}

    if ctype == "file":
        raw = str(item.get("path", ""))
        exists = bool(raw) and Path(raw).expanduser().exists()
        return {"id": check_id, "status": "ready" if exists else "missing",
                "reason_code": "ok" if exists else "file_missing",
                "detail": "%s %s" % (raw, "exists" if exists else "missing")}

    return {"id": check_id, "status": "unavailable", "reason_code": "unsupported_check",
            "detail": "unsupported check type: %r" % (ctype,)}


def run(manifest, capabilities):
    results = []
    required_missing = False
    required_unavailable = False
    optional_problem = False
    for dependency in manifest.get("dependencies", []):
        if capabilities and not (capabilities & set(dependency.get("capabilities", []))):
            continue
        checks = [check_one(item) for item in dependency.get("checks", [])]
        required_checks = [c for c in checks if c["status"] != "ready" and
                           any(item.get("required") and item.get("id") == c["id"]
                               for item in dependency.get("checks", []))]
        if required_checks:
            if any(c["status"] == "missing" for c in required_checks):
                status = "missing"
            else:
                status = "unavailable"
        elif any(c["status"] != "ready" for c in checks):
            status = "partial"
        else:
            status = "ready"
        if dependency.get("required"):
            if status == "missing":
                required_missing = True
            elif status == "unavailable":
                required_unavailable = True
            elif status == "partial":
                optional_problem = True
        elif status != "ready":
            optional_problem = True
        entry = {
            "id": dependency.get("id"),
            "type": dependency.get("type"),
            "required": bool(dependency.get("required")),
            "status": status,
            "checks": checks,
        }
        if status == "missing":
            entry["setup"] = {
                key: dependency.get("setup", {}).get(key)
                for key in ("official_home_url", "official_docs_url", "download_url", "steps", "verify")
                if dependency.get("setup", {}).get(key)
            }
        results.append(entry)

    if required_missing:
        overall = "needs_setup"
        next_action = "install missing required dependencies listed in setup, then rerun this check"
    elif required_unavailable:
        overall = "unavailable"
        next_action = "fix the incompatible or unavailable dependency, then rerun this check"
    elif optional_problem:
        overall = "partial"
        next_action = "core flow continues; optional dependency problems are listed"
    else:
        overall = "ready"
        next_action = "skip setup guidance and run make_plot.py directly"
    return {"status": overall, "next_action": next_action, "dependencies": results}


def main(argv=None):
    parser = argparse.ArgumentParser(description="check runtime dependencies for bio-sample-errorbar")
    parser.add_argument("--capability", action="append", default=[],
                        help="capability to check (repeatable): sample-stats, figure-export, caption-result")
    parser.add_argument("--manifest", type=Path, default=MANIFEST)
    args = parser.parse_args(argv)
    try:
        manifest = json.loads(args.manifest.read_text(encoding="utf-8-sig"))
        if not isinstance(manifest, dict):
            raise ValueError("manifest root must be a JSON object")
    except Exception as exc:
        print(json.dumps({"status": "unavailable", "reason_code": "manifest_error",
                          "error": str(exc)}, ensure_ascii=False, indent=2))
        return 2
    declared = set(manifest.get("capabilities", []))
    unknown = set(args.capability) - declared
    if unknown:
        print(json.dumps({"status": "unavailable", "reason_code": "unknown_capability",
                          "error": sorted(unknown)}, ensure_ascii=False, indent=2))
        return 2
    report = run(manifest, set(args.capability))
    report["requested_capabilities"] = args.capability
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report["status"] in ("ready", "partial") else 1


if __name__ == "__main__":
    sys.exit(main())
