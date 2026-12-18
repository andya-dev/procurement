"""
Cross-platform readiness gate + browser launcher for BUYAMIA Like-for-Like Price Check.

Waits until:
  1. Router /v1/health responds with HTTP 200
  2. 100% of required backend engines (e.g. A,C or A,B,C) report status == "ok"
  3. Standalone UI GET /check responds with HTTP 200

Then syncs Router canary weights to only the healthy engines and opens
http://localhost:<port>/check in the default browser (macOS / Windows / Linux / WSL).
"""

from __future__ import annotations

import argparse
import json
import os
import platform
import subprocess
import sys
import time
import urllib.request
import webbrowser


def _open_browser(url: str) -> None:
    if os.getenv("CI") or os.getenv("BUYAMIA_NO_BROWSER") == "1":
        return
    try:
        rel = platform.release().lower()
        if "microsoft" in rel or "wsl" in rel:
            subprocess.Popen(
                ["cmd.exe", "/c", "start", "", url],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            return
        webbrowser.open(url, new=2)
    except Exception:
        pass


def _sync_weights(base_url: str, required: list[str]) -> None:
    req_set = {r.upper() for r in required}
    if req_set == {"A", "B", "C"}:
        weights = {"a": 34, "b": 33, "c": 33}
    elif req_set == {"A", "C"}:
        weights = {"a": 50, "b": 0, "c": 50}
    elif req_set == {"A"}:
        weights = {"a": 100, "b": 0, "c": 0}
    else:
        return
    try:
        req = urllib.request.Request(
            f"{base_url}/router/weights",
            data=json.dumps(weights).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        urllib.request.urlopen(req, timeout=5)
    except Exception:
        pass


def main() -> int:
    parser = argparse.ArgumentParser(description="Wait for BUYAMIA backends and open /check UI.")
    parser.add_argument("--url", default="http://127.0.0.1:8010", help="Base Router URL")
    parser.add_argument("--display-url", default="http://localhost:8010", help="Browser-facing URL")
    parser.add_argument("--open-path", default="/check", help="Path to auto-open once ready")
    parser.add_argument("--require", default="A,C", help="Comma-separated required engines (e.g. A,C or A,B,C)")
    parser.add_argument("--timeout", type=int, default=90, help="Max seconds to wait")
    parser.add_argument("--no-open", action="store_true", help="Do not open browser")
    args = parser.parse_args()

    required = [x.strip().upper() for x in args.require.split(",") if x.strip()]
    base = args.url.rstrip("/")
    display = args.display_url.rstrip("/")
    deadline = time.time() + args.timeout

    print(f"Waiting for BUYAMIA Router & backends ({', '.join(required)}) to become 100% ready...")
    last_status = "starting"

    while time.time() < deadline:
        try:
            with urllib.request.urlopen(f"{base}/v1/health", timeout=4) as resp:
                if resp.status != 200:
                    time.sleep(1.5)
                    continue
                health = json.loads(resp.read().decode("utf-8"))

            backends = health.get("backends", {})
            states = {k: backends.get(k, {}).get("status", "down") for k in required}
            last_status = ", ".join(f"{k}:{v}" for k, v in states.items())

            if all(v == "ok" for v in states.values()):
                with urllib.request.urlopen(f"{base}{args.open_path}", timeout=4) as ui_resp:
                    if ui_resp.status == 200:
                        _sync_weights(base, required)
                        print("")
                        print("All required services are 100% UP:")
                        for k in ("A", "B", "C"):
                            st = backends.get(k, {}).get("status", "down")
                            label = {"A": "Python FastAPI (:8001)", "B": "Rust Actix     (:8002)", "C": "Go Fiber v3    (:8003)"}[k]
                            mark = "OK  " if st == "ok" else ("SKIP" if k not in required else "DOWN")
                            print(f"  [{mark}] {label} -> {st}")
                        sm = health.get("semantic_matcher", {})
                        print(f"  [OK  ] Router & UI    (:8010) -> ready (matcher: {sm.get('mode', 'active')})")
                        print("")
                        target = f"{display}{args.open_path}"
                        print(f"  Price Check UI (/v1/check):  {target}")
                        print(f"  Full Procurement Platform:   {display}")
                        print(f"  Swagger API Docs:            {display}/docs")
                        print("")
                        if not args.no_open:
                            print(f"Opening {target} in your default browser...")
                            _open_browser(target)
                        return 0
        except Exception as exc:
            last_status = f"waiting ({type(exc).__name__})"

        time.sleep(1.5)

    print(f"ERROR: Timed out after {args.timeout}s waiting for backends ({last_status}).", file=sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
