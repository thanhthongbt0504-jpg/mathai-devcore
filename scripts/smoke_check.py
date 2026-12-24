#!/usr/bin/env python3
"""Read-only smoke check for a deployed MATHAI DEVCORE release candidate."""
import json
import sys
from urllib.error import URLError
from urllib.request import Request, urlopen


def fetch_json(base_url, path):
    request = Request(base_url.rstrip("/") + path, headers={"Accept": "application/json"})
    with urlopen(request, timeout=15) as response:
        if response.status != 200:
            raise RuntimeError(f"{path}: unexpected HTTP status {response.status}")
        return json.loads(response.read().decode("utf-8"))


def main():
    base_url = sys.argv[1] if len(sys.argv) > 1 else "https://mathai-devcore.onrender.com"
    try:
        health = fetch_json(base_url, "/health")
        if health.get("status") != "ok" or health.get("database") != "connected":
            raise RuntimeError("Health check did not report an available database")

        version = fetch_json(base_url, "/api/version")
        if version.get("phase") != "10-release-readiness":
            raise RuntimeError("Unexpected application phase")
        if version.get("release_channel") != "candidate":
            raise RuntimeError("Unexpected release channel")
        if version.get("automatic_code_execution") is not False:
            raise RuntimeError("Unexpected code-execution policy")
        if version.get("automatic_merge") is not False or version.get("automatic_deployment") is not False:
            raise RuntimeError("Unexpected approval policy")

        print("PASS: health and database connectivity")
        print(f"PASS: {version.get('service')} {version.get('version')} ({version.get('release_channel')})")
        return 0
    except (URLError, TimeoutError, ValueError, RuntimeError) as exc:
        print(f"FAIL: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
