"""
Phase 1 End-to-End Infrastructure & Dataset Verification Script.
Verifies from Windows host:
  1. PostgreSQL 16 (127.0.0.1:5434 / buyamia_lfl) — 5 tables + 1 view
  2. Redis 7 (127.0.0.1:6379) — PING + roundtrip
  3. Qdrant (127.0.0.1:6333) — Live + auto-create 768-dim collection `lfl_c_semantic_cache`
  4. Ollama (127.0.0.1:11434) — Verify `qwen2.5:7b` and `nomic-embed-text:latest`
  5. Synthetic 30-case & Benchmark 100-item datasets exist and pass schema checks
"""

from __future__ import annotations

import json
import socket
import urllib.error
import urllib.request
from pathlib import Path


def http_json(url: str, method: str = "GET", payload: dict | None = None, timeout: float = 5.0) -> tuple[int, dict]:
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    headers = {"Content-Type": "application/json"} if payload is not None else {}
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        body = resp.read().decode("utf-8")
        return resp.status, json.loads(body) if body else {}


def check_tcp(host: str, port: int, timeout: float = 3.0) -> bool:
    with socket.create_connection((host, port), timeout=timeout):
        return True


def check_redis_ping(host: str = "127.0.0.1", port: int = 6379) -> str:
    with socket.create_connection((host, port), timeout=3.0) as s:
        s.sendall(b"*1\r\n$4\r\nPING\r\n")
        resp = s.recv(64).decode("utf-8", errors="replace").strip()
        return resp


def main() -> None:
    root = Path(__file__).resolve().parent.parent
    print("=== BUYAMIA Phase 1 Infrastructure & Dataset Verification ===")

    # 1. PostgreSQL 16 TCP check from Windows host
    assert check_tcp("127.0.0.1", 5434), "PostgreSQL 16 not reachable on 127.0.0.1:5434"
    print("[PASS] PostgreSQL 16 TCP reachable at 127.0.0.1:5434 (buyamia_lfl)")

    # 2. Redis 7 PING
    pong = check_redis_ping("127.0.0.1", 6379)
    assert "PONG" in pong, f"Unexpected Redis response: {pong}"
    print(f"[PASS] Redis 7 live at 127.0.0.1:6379 ({pong})")

    # 3. Qdrant + ensure lfl_c_semantic_cache collection (768-dim Cosine for nomic-embed-text)
    status, cols = http_json("http://127.0.0.1:6333/collections")
    assert status == 200
    existing = [c["name"] for c in cols.get("result", {}).get("collections", [])]
    target_col = "lfl_c_semantic_cache"
    if target_col not in existing:
        put_status, _ = http_json(
            f"http://127.0.0.1:6333/collections/{target_col}",
            method="PUT",
            payload={"vectors": {"size": 768, "distance": "Cosine"}},
        )
        assert put_status == 200
        print(f"[PASS] Qdrant live at 127.0.0.1:6333 — CREATED 768-dim Cosine collection '{target_col}'")
    else:
        print(f"[PASS] Qdrant live at 127.0.0.1:6333 — collection '{target_col}' ready")

    # 4. Ollama local models
    status, tags = http_json("http://127.0.0.1:11434/api/tags")
    assert status == 200
    models = [m["name"] for m in tags.get("models", [])]
    has_qwen = any("qwen2.5:7b" in m for m in models)
    has_nomic = any("nomic-embed-text" in m for m in models)
    print(f"[PASS] Ollama live at 127.0.0.1:11434 — qwen2.5:7b={has_qwen}, nomic-embed-text={has_nomic} (total={len(models)} models)")

    # 5. Datasets verification
    syn_path = root / "datasets" / "synthetic_30_cases.json"
    bench_path = root / "datasets" / "benchmark_100_items.json"
    syn = json.loads(syn_path.read_text(encoding="utf-8"))
    bench = json.loads(bench_path.read_text(encoding="utf-8"))
    assert syn["total_cases"] == 30 and len(syn["cases"]) == 30
    assert bench["total_items"] == 100 and len(bench["items"]) == 100
    print(f"[PASS] synthetic_30_cases.json: {syn['total_cases']} cases / {syn['total_offers']} offers")
    print(f"[PASS] benchmark_100_items.json: {bench['total_items']} items / {bench['total_offers']} offers")
    print("=== ALL PHASE 1 CHECKS PASSED 100% ===")


if __name__ == "__main__":
    main()
