import asyncio
import json
from pathlib import Path
import httpx
from compare_abc import run_suite_3_chaos_and_reliability, ROUTER_URL, ROOT_DIR


async def main() -> None:
    async with httpx.AsyncClient(base_url=ROUTER_URL, timeout=120.0) as client:
        s3 = await run_suite_3_chaos_and_reliability(client, "c")
        print(json.dumps(s3, indent=2))
        assert s3["passed"] == 4, f"Expected 4/4 on Option C, got {s3}"

    res_path = ROOT_DIR / "benchmark" / "results_abc.json"
    data = json.loads(res_path.read_text(encoding="utf-8"))
    data["options"]["c"]["suite3_chaos"] = s3
    res_path.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    print("[OK] Updated results_abc.json with Option C 4/4 Chaos Pass!")


if __name__ == "__main__":
    asyncio.run(main())
