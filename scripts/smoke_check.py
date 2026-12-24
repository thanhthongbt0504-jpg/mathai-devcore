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


EXPECTED_VERSION = "1.0.0-rc.1"
EXPECTED_PHASE = "10-release-readiness"
EXPECTED_SERVICE = "MATHAI DEVCORE"
EXPECTED_HEALTH_SERVICE = "mathai-devcore-phase10"


def validate_release_payloads(health, version):
    """Validate that health and version endpoints describe the same RC."""
    if health.get("status") != "ok" or health.get("database") != "connected":
        raise RuntimeError("Health check did not report an available database")
    if health.get("service") != EXPECTED_HEALTH_SERVICE:
        raise RuntimeError("Unexpected health service marker")

    if version.get("service") != EXPECTED_SERVICE:
        raise RuntimeError("Unexpected service name")
    if version.get("version") != EXPECTED_VERSION:
        raise RuntimeError("Unexpected release version")
    if version.get("phase") != EXPECTED_PHASE:
        raise RuntimeError("Unexpected application phase")
    if version.get("release_channel") != "candidate":
        raise RuntimeError("Unexpected release channel")
    if version.get("approval_mode") != "manual":
        raise RuntimeError("Unexpected approval mode")
    if version.get("automatic_code_execution") is not False:
        raise RuntimeError("Unexpected code-execution policy")
    if version.get("automatic_merge") is not False or version.get("automatic_deployment") is not False:
        raise RuntimeError("Unexpected approval policy")


def main():
    base_url = sys.argv[1] if len(sys.argv) > 1 else "https://mathai-devcore.onrender.com"
    try:
        health = fetch_json(base_url, "/health")
        version = fetch_json(base_url, "/api/version")
        validate_release_payloads(health, version)

        print("PASS: health and database connectivity")
        print(f"PASS: {version.get('service')} {version.get('version')} ({version.get('release_channel')})")
        return 0
    except (URLError, TimeoutError, ValueError, RuntimeError) as exc:
        print(f"FAIL: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
