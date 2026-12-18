import json
import os
import urllib.request
from pathlib import Path
from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parent / ".env")
key = os.environ["GEMINI_API_KEY"]
base = os.getenv("GEMINI_BASE_URL", "https://generativelanguage.googleapis.com/v1beta")

# 1. List models
try:
    with urllib.request.urlopen(f"{base}/models?key={key}", timeout=15) as r:
        data = json.loads(r.read())
        print("=== AVAILABLE MODELS ===")
        for m in data.get("models", []):
            name = m.get("name", "")
            methods = m.get("supportedGenerationMethods", [])
            if any(k in name for k in ("gemini-3", "gemini-2", "embed")):
                print(f"  {name} -> {methods}")
except Exception as e:
    print("List models failed:", e)

# 2. Test candidate Tier-2 chat models & cloud embedding models live
for model in ["gemini-3.5-flash-lite", "gemini-3.5-flash", "gemini-2.5-flash-lite", "gemini-2.5-pro", "gemini-3-pro-preview", "gemini-3-flash-preview"]:
    try:
        req = urllib.request.Request(
            f"{base}/models/{model}:generateContent?key={key}",
            data=json.dumps({"contents": [{"role": "user", "parts": [{"text": "Reply OK"}]}]}).encode(),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=15) as r:
            d = json.loads(r.read())
            txt = d["candidates"][0]["content"]["parts"][0]["text"].strip()
            print(f"[CHAT OK] {model} -> {txt[:40]}")
    except Exception as e:
        print(f"[CHAT ERR] {model} -> {e}")

for emodel in ["gemini-embedding-001", "text-embedding-004", "embedding-001"]:
    try:
        req = urllib.request.Request(
            f"{base}/models/{emodel}:embedContent?key={key}",
            data=json.dumps({"content": {"parts": [{"text": "Oatside Barista Blend 1L"}]}, "outputDimensionality": 768}).encode(),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=15) as r:
            d = json.loads(r.read())
            dim = len(d.get("embedding", {}).get("values", []))
            print(f"[EMBED OK] {emodel} -> dim={dim}")
    except Exception as e:
        print(f"[EMBED ERR] {emodel} -> {e}")
