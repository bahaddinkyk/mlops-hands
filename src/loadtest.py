"""Gateway uzerinden yuk testi (K1 / L6): gecikme yuzdelikleri, RPS, hata dagilimi.

Ornekler:
  python src/loadtest.py --gateway https://<route> --key demo-predict-key --model wine-sklearn -c 10 -d 30
  python src/loadtest.py --gateway https://<route> --key demo-chat-key --model qwen -c 2 -n 6
Tahmin modelleri icin rastgele bir sarap ornegi, LLM icin kisa bir soru gonderir (onbellege
takilmasin diye temperature=0.7). Sonuc: p50/p95/p99, saniyedeki istek, token/sn (LLM).
"""
from __future__ import annotations

import argparse
import asyncio
import random
import statistics
import time
from collections import Counter

import httpx

ROWS = [
    [14.23, 1.71, 2.43, 15.6, 127, 2.8, 3.06, 0.28, 2.29, 5.64, 1.04, 3.92, 1065],
    [12.37, 0.94, 1.36, 10.6, 88, 1.98, 0.57, 0.28, 0.42, 1.95, 1.05, 1.82, 520],
    [12.86, 1.35, 2.32, 18.0, 122, 1.51, 1.25, 0.21, 0.94, 4.1, 0.76, 1.29, 630],
]
FEATURES = ["alcohol", "malic_acid", "ash", "alcalinity_of_ash", "magnesium", "total_phenols", "flavanoids",
            "nonflavanoid_phenols", "proanthocyanins", "color_intensity", "hue",
            "od280_od315_of_diluted_wines", "proline"]
QUESTIONS = ["What is MLOps?", "What is Kubernetes?", "Explain model drift briefly.", "What is a GPU?"]


def percentile(values: list[float], p: float) -> float:
    if not values:
        return 0.0
    s = sorted(values)
    return s[min(len(s) - 1, int(round(p / 100 * (len(s) - 1))))]


async def worker(client, url, headers, payload_fn, deadline, max_req, results, counter):
    while time.perf_counter() < deadline and (max_req is None or counter["sent"] < max_req):
        counter["sent"] += 1
        t = time.perf_counter()
        try:
            r = await client.post(url, json=payload_fn(), headers=headers)
            dt = time.perf_counter() - t
            tokens = 0
            if r.status_code == 200 and "usage" in r.text:
                tokens = (r.json().get("usage") or {}).get("completion_tokens", 0)
            results.append((r.status_code, dt, tokens))
        except httpx.HTTPError as exc:
            results.append((type(exc).__name__, time.perf_counter() - t, 0))


async def run(gateway, key, model, concurrency, duration, requests, url=None):
    chat = model in ("qwen", "auto") or "qwen" in model
    if url is None:  # varsayilan: gateway uzerinden
        base = gateway.rstrip("/")
        url = f"{base}/v1/chat/completions" if chat else f"{base}/v1/models/{model}/predict"

    def payload():
        if chat:
            return {"model": model, "temperature": 0.7, "max_tokens": 48,
                    "messages": [{"role": "user", "content": random.choice(QUESTIONS)}]}
        return [dict(zip(FEATURES, random.choice(ROWS), strict=True))]

    headers = {"Authorization": f"Bearer {key}"} if key else {}
    results: list = []
    counter = {"sent": 0}
    deadline = time.perf_counter() + (duration if requests is None else 10_000)
    start = time.perf_counter()
    async with httpx.AsyncClient(timeout=90) as client:
        await asyncio.gather(*[worker(client, url, headers, payload, deadline, requests, results, counter)
                               for _ in range(concurrency)])
    wall = time.perf_counter() - start
    ok = [dt for s, dt, _ in results if s == 200]
    tok = sum(t for s, _, t in results if s == 200)
    codes = Counter(str(s) for s, _, _ in results)
    print(f"hedef={url}")
    print(f"model={model} eszamanli={concurrency} istek={len(results)} sure={wall:.1f}s")
    print(f"durum kodlari: {dict(codes)}  hata orani: %{100 * (1 - len(ok) / max(len(results), 1)):.1f}")
    print(f"RPS={len(ok) / wall:.1f}  p50={percentile(ok, 50) * 1000:.0f}ms  p95={percentile(ok, 95) * 1000:.0f}ms"
          f"  p99={percentile(ok, 99) * 1000:.0f}ms  ort={statistics.mean(ok) * 1000 if ok else 0:.0f}ms")
    if chat and ok:
        print(f"LLM: toplam cikti token={tok}, sistem hizi ~{tok / wall:.1f} token/sn")
    return {"codes": dict(codes), "ok": len(ok), "p95_ms": percentile(ok, 95) * 1000}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--gateway", default="", help="gateway adresi (Route)")
    ap.add_argument("--key", default="", help="gateway API anahtari")
    ap.add_argument("--url", default=None,
                    help="gateway'i atlayip dogrudan bu adrese vur (or. http://wine-api:8000/predict, HPA testi)")
    ap.add_argument("--model", default="wine-sklearn")
    ap.add_argument("-c", "--concurrency", type=int, default=10)
    ap.add_argument("-d", "--duration", type=float, default=30)
    ap.add_argument("-n", "--requests", type=int, default=None, help="sure yerine toplam istek sayisi")
    a = ap.parse_args()
    if not a.url and not (a.gateway and a.key):
        ap.error("--gateway ve --key ya da --url gerekli")
    asyncio.run(run(a.gateway, a.key, a.model, a.concurrency, a.duration, a.requests, a.url))


if __name__ == "__main__":
    main()
