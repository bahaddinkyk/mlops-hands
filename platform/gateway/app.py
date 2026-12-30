"""AI Gateway: kurum ici modellere tek, guvenli giris noktasi.

Ne yapar:
  * Kimlik dogrulama : `Authorization: Bearer <anahtar>` ya da `x-api-key`.
                       Anahtarlar duz metin degil, SHA-256 ozeti olarak saklanir.
  * Yetkilendirme    : Her anahtarin rolleri (predict, chat, admin) ve izinli modelleri vardir.
  * Hiz sinirlama    : Anahtar basina dakikalik token bucket (bellekte; uretimde Redis).
  * Yonlendirme      : Klasik ML -> /v1/models/{model}/predict
                       (arka uc: kendi FastAPI servisimiz ya da KServe V2 / Open Inference
                        Protocol konusan bir model sunucusu - OpenShift AI, MLServer, Triton)
                       LLM (OpenAI uyumlu, Ollama/vLLM) -> /v1/chat/completions
  * Devre kesici     : Ust uste hata veren arka uca bir sure hic gitmez, hemen 503 doner
                       (circuit breaker: kapali -> acik -> yari acik -> kapali).
  * Gozlem           : Prometheus metrikleri (/metrics), istek kimligi (x-request-id),
                       JSON denetim kaydi (prompt icerigi yazilmaz).

Ayarlar ortam degiskenleriyle verilir (bkz. config.example.yaml ve README).
"""
from __future__ import annotations

import hashlib
import hmac
import json
import logging
import os
import time
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Annotated, Any

import httpx
import yaml
from fastapi import Depends, FastAPI, HTTPException, Request, Response
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Gauge, Histogram, generate_latest

log = logging.getLogger("gateway.audit")
logging.basicConfig(level=logging.INFO, format="%(message)s")

REQUESTS = Counter("gateway_requests_total", "Gateway istekleri",
                   ["route", "model", "tenant", "status"])
LATENCY = Histogram("gateway_request_seconds", "Uctan uca gecikme", ["route", "model"],
                    buckets=(0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1, 2.5, 5, 10, 30))
UPSTREAM_ERRORS = Counter("gateway_upstream_errors_total", "Arka uc hatalari", ["model"])
CIRCUIT_OPEN = Gauge("gateway_circuit_open", "Devre acik mi (1=acik)", ["model"])
CIRCUIT_REJECTED = Counter("gateway_circuit_rejected_total", "Devre acikken reddedilen istekler", ["model"])
RATE_LIMITED = Counter("gateway_rate_limited_total", "Hiz sinirina takilan istekler", ["tenant"])


# --------------------------------------------------------------------------- ayarlar
@dataclass
class ApiKey:
    name: str
    sha256: str
    roles: set[str]
    models: set[str]          # "*" = hepsi
    rate_per_min: int = 60


@dataclass
class Settings:
    keys: list[ApiKey]
    backends: dict[str, str]                  # model adi -> arka uc temel URL
    llm_url: str | None
    llm_models: set[str]
    max_tokens_cap: int = 512
    llm_timeout_s: float = 60.0      # LLM yaniti (ozellikle CPU'da) klasik modelden cok daha uzun surer
    timeout_s: float = 30.0
    max_batch: int = 100
    circuit_failures: int = 3        # ust uste bu kadar hatada devre acilir
    circuit_cooldown_s: float = 15.0  # acik kalma suresi; sonra 1 deneme istegi gecer
    v2_backends: dict[str, dict[str, Any]] = field(default_factory=dict)  # KServe V2 arka uclari
    extra: dict[str, Any] = field(default_factory=dict)


def _env_url(model: str, default: str) -> str:
    return os.environ.get(f"BACKEND_{model.upper().replace('-', '_')}", default)


def _load_v2_backends(raw: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """v2_backends: {model: {url, model_name, input_name, datatype, features: [...]}}"""
    out: dict[str, dict[str, Any]] = {}
    for model, cfg in raw.items():
        out[model] = {
            "url": _env_url(model, cfg["url"]).rstrip("/"),
            "model_name": cfg.get("model_name", model),
            "input_name": cfg.get("input_name", "X"),
            "datatype": cfg.get("datatype", "FP64"),
            "features": list(cfg["features"]),
        }
    return out


def load_settings() -> Settings:
    path = Path(os.environ.get("GATEWAY_CONFIG", Path(__file__).with_name("config.example.yaml")))
    raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    keys = [ApiKey(name=k["name"], sha256=k["sha256"].lower(), roles=set(k["roles"]),
                   models=set(k.get("models", ["*"])), rate_per_min=int(k.get("rate_per_min", 60)))
            for k in raw.get("keys", [])]
    llm = raw.get("llm", {}) or {}
    return Settings(
        keys=keys,
        backends={m: _env_url(m, url) for m, url in (raw.get("backends") or {}).items()},
        v2_backends=_load_v2_backends(raw.get("v2_backends") or {}),
        llm_url=os.environ.get("LLM_BACKEND_URL", llm.get("url")),
        llm_models=set(filter(None, os.environ["LLM_MODELS"].split(","))) if os.environ.get("LLM_MODELS")
        else set(llm.get("models", [])),
        max_tokens_cap=int(llm.get("max_tokens_cap", 512)),
        llm_timeout_s=float(llm.get("timeout_s", 60)),
        timeout_s=float(raw.get("timeout_s", 30)),
        max_batch=int(raw.get("max_batch", 100)),
        circuit_failures=int((raw.get("circuit") or {}).get("failures", 3)),
        circuit_cooldown_s=float((raw.get("circuit") or {}).get("cooldown_s", 15)),
    )


def hash_key(plain: str) -> str:
    return hashlib.sha256(plain.encode()).hexdigest()


# --------------------------------------------------------------------------- hiz siniri
class RateLimiter:
    """Anahtar basina token bucket. Tek replika icin yeterli; coklu replikada Redis kullan."""

    def __init__(self) -> None:
        self._b: dict[str, tuple[float, float]] = {}

    def allow(self, key: str, per_min: int) -> bool:
        now = time.monotonic()
        tokens, last = self._b.get(key, (float(per_min), now))
        tokens = min(per_min, tokens + (now - last) * per_min / 60.0)
        if tokens < 1:
            self._b[key] = (tokens, now)
            return False
        self._b[key] = (tokens - 1, now)
        return True


# --------------------------------------------------------------------------- devre kesici
class CircuitBreaker:
    """Arka uc basina devre kesici.

    kapali    : istekler gecer; ust uste `failures` hata olursa -> acik
    acik      : `cooldown_s` boyunca istek hic gonderilmez, hemen 503 doner
    yari acik : sure dolunca TEK deneme istegi gecer; basariliysa -> kapali, degilse -> acik
    Bellekte tutulur (replika basina); coklu replikada her replika kendi devresini yonetir.
    """

    def __init__(self, failures: int, cooldown_s: float, clock=time.monotonic) -> None:
        self.failures, self.cooldown_s, self.clock = failures, cooldown_s, clock
        self._fails: dict[str, int] = {}
        self._opened_at: dict[str, float] = {}
        self._probing: set[str] = set()

    def state(self, model: str) -> str:
        if model not in self._opened_at:
            return "closed"
        if self.clock() - self._opened_at[model] >= self.cooldown_s:
            return "half_open"
        return "open"

    def allow(self, model: str) -> bool:
        st = self.state(model)
        if st == "closed":
            return True
        if st == "half_open" and model not in self._probing:
            self._probing.add(model)  # sadece bir deneme istegi
            return True
        return False

    def retry_after(self, model: str) -> int:
        left = self.cooldown_s - (self.clock() - self._opened_at.get(model, self.clock()))
        return max(1, int(left + 0.999))

    def success(self, model: str) -> None:
        self._fails.pop(model, None)
        self._opened_at.pop(model, None)
        self._probing.discard(model)
        CIRCUIT_OPEN.labels(model).set(0)

    def failure(self, model: str) -> None:
        self._probing.discard(model)
        n = self._fails.get(model, 0) + 1
        self._fails[model] = n
        if n >= self.failures or model in self._opened_at:
            self._opened_at[model] = self.clock()
            CIRCUIT_OPEN.labels(model).set(1)


# --------------------------------------------------------------------------- uygulama
app = FastAPI(title="MLOps AI Gateway", version="0.1.0")
app.state.settings = load_settings()
app.state.limiter = RateLimiter()
app.state.breaker = CircuitBreaker(app.state.settings.circuit_failures, app.state.settings.circuit_cooldown_s)
app.state.http = None  # testlerde MockTransport ile degistirilir


def get_http() -> httpx.AsyncClient:
    if app.state.http is None:
        app.state.http = httpx.AsyncClient(timeout=app.state.settings.timeout_s)
    return app.state.http


def authenticate(request: Request) -> ApiKey:
    auth = request.headers.get("authorization", "")
    plain = auth[7:] if auth.lower().startswith("bearer ") else request.headers.get("x-api-key", "")
    if not plain:
        raise HTTPException(401, "API anahtari gerekli", headers={"WWW-Authenticate": "Bearer"})
    digest = hash_key(plain)
    for k in app.state.settings.keys:
        if hmac.compare_digest(digest, k.sha256):
            if not app.state.limiter.allow(k.name, k.rate_per_min):
                RATE_LIMITED.labels(k.name).inc()
                raise HTTPException(429, "Hiz siniri asildi", headers={"Retry-After": "60"})
            request.state.tenant = k.name
            return k
    raise HTTPException(401, "Gecersiz API anahtari")


Key = Annotated[ApiKey, Depends(authenticate)]
Http = Annotated[httpx.AsyncClient, Depends(get_http)]


def require(key: ApiKey, role: str, model: str) -> None:
    if role not in key.roles and "admin" not in key.roles:
        raise HTTPException(403, f"'{role}' yetkisi yok")
    if "*" not in key.models and model not in key.models:
        raise HTTPException(403, f"'{model}' modeline erisim yok")


@app.middleware("http")
async def observe(request: Request, call_next):
    rid = request.headers.get("x-request-id") or uuid.uuid4().hex
    request.state.rid, request.state.tenant, request.state.model = rid, "-", "-"
    start = time.perf_counter()
    status = 500
    try:
        response = await call_next(request)
        status = response.status_code
        response.headers["x-request-id"] = rid
        return response
    finally:
        route = request.scope.get("route")
        route_path = getattr(route, "path", "unmatched")
        dur = time.perf_counter() - start
        if route_path not in ("/metrics", "/healthz"):
            REQUESTS.labels(route_path, request.state.model, request.state.tenant, str(status)).inc()
            LATENCY.labels(route_path, request.state.model).observe(dur)
            log.info(json.dumps({"rid": rid, "tenant": request.state.tenant, "route": route_path,
                                 "model": request.state.model, "status": status,
                                 "ms": round(dur * 1000, 1)}))


async def forward(client: httpx.AsyncClient, model: str, url: str, payload: Any, rid: str,
                  timeout: float | None = None):
    breaker: CircuitBreaker = app.state.breaker
    if not breaker.allow(model):
        CIRCUIT_REJECTED.labels(model).inc()
        raise HTTPException(503, f"'{model}' gecici olarak devre disi (arka uc hata veriyor)",
                            headers={"Retry-After": str(breaker.retry_after(model))})
    try:
        kwargs = {"timeout": timeout} if timeout else {}
        r = await client.post(url, json=payload, headers={"x-request-id": rid}, **kwargs)
    except httpx.HTTPError as exc:
        UPSTREAM_ERRORS.labels(model).inc()
        breaker.failure(model)
        raise HTTPException(502, f"Arka uca ulasilamadi: {type(exc).__name__}") from exc
    if r.status_code >= 500:
        UPSTREAM_ERRORS.labels(model).inc()
        breaker.failure(model)
        raise HTTPException(502, "Arka uc hatasi")
    breaker.success(model)  # 4xx de arka ucun ayakta oldugunu gosterir
    if r.status_code >= 400:
        is_json = r.headers.get("content-type", "").startswith("application/json")
        raise HTTPException(r.status_code, r.json() if is_json else r.text)
    return r.json()


# --------------------------------------------------------------------------- uc noktalar
@app.get("/healthz")
def healthz():
    return {"status": "ok"}


@app.get("/readyz")
async def readyz(client: Http):
    s = app.state.settings
    checks: dict[str, bool] = {}
    for model, base in s.backends.items():
        try:
            checks[model] = (await client.get(f"{base}/health")).status_code == 200
        except httpx.HTTPError:
            checks[model] = False
    for model, cfg in s.v2_backends.items():
        try:
            r = await client.get(f"{cfg['url']}/v2/models/{cfg['model_name']}/ready")
            checks[model] = r.status_code == 200
        except httpx.HTTPError:
            checks[model] = False
    ok = all(checks.values()) if checks else False
    return Response(json.dumps({"ready": ok, "backends": checks}), status_code=200 if ok else 503,
                    media_type="application/json")


@app.get("/metrics")
def metrics():
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)


@app.get("/v1/models")
def list_models(key: Key):
    s = app.state.settings
    every = list(s.backends) + list(s.v2_backends) + sorted(s.llm_models)
    allowed = every if "*" in key.models else [m for m in every if m in key.models]
    return {"data": [{"id": m, "type": "chat" if m in s.llm_models else "predict"} for m in allowed]}


@app.post("/v1/models/{model}/predict")
async def predict(model: str, request: Request, key: Key, client: Http):
    request.state.model = model
    require(key, "predict", model)
    s = app.state.settings
    if model not in s.backends and model not in s.v2_backends:
        raise HTTPException(404, f"Model bulunamadi: {model}")
    body = await request.json()
    if not isinstance(body, list) or not body:
        raise HTTPException(422, "Govde bos olmayan bir liste olmali")
    if len(body) > s.max_batch:
        raise HTTPException(413, f"En fazla {s.max_batch} kayit gonderilebilir")
    if model in s.v2_backends:
        cfg = s.v2_backends[model]
        payload = to_v2_request(body, cfg)
        out = await forward(client, model, f"{cfg['url']}/v2/models/{cfg['model_name']}/infer",
                            payload, request.state.rid)
        return from_v2_response(out)
    return await forward(client, model, f"{s.backends[model]}/predict", body, request.state.rid)


def to_v2_request(rows: list[Any], cfg: dict[str, Any]) -> dict[str, Any]:
    """[{ozellik: deger}, ...] -> KServe V2 (Open Inference Protocol) tensor istegi.

    Istemci her iki arka uc turune de ayni govdeyi gonderir; ozellik sirasi config'ten gelir."""
    feats = cfg["features"]
    data: list[float] = []
    for i, row in enumerate(rows):
        if not isinstance(row, dict):
            raise HTTPException(422, f"{i}. kayit bir nesne olmali")
        missing = [f for f in feats if f not in row]
        if missing:
            raise HTTPException(422, f"{i}. kayitta eksik ozellik: {', '.join(missing)}")
        try:
            data.extend(float(row[f]) for f in feats)
        except (TypeError, ValueError) as exc:
            raise HTTPException(422, f"{i}. kayitta sayi olmayan deger") from exc
    return {"inputs": [{"name": cfg["input_name"], "shape": [len(rows), len(feats)],
                        "datatype": cfg["datatype"], "data": data}]}


def from_v2_response(out: dict[str, Any]) -> dict[str, Any]:
    """V2 yanitinin ilk ciktisini, kendi servisimizle ayni bicime cevirir."""
    try:
        return {"predictions": list(out["outputs"][0]["data"])}
    except (KeyError, IndexError, TypeError) as exc:
        raise HTTPException(502, "Arka uc yaniti beklenen V2 biciminde degil") from exc


@app.post("/v1/chat/completions")
async def chat(request: Request, key: Key, client: Http):
    s = app.state.settings
    body = await request.json()
    model = str(body.get("model", ""))
    request.state.model = model or "-"
    require(key, "chat", model)
    if not s.llm_url or model not in s.llm_models:
        raise HTTPException(404, f"LLM modeli bulunamadi: {model}")
    if body.get("stream"):
        raise HTTPException(400, "Stream bu surumde desteklenmiyor (alistirma A4)")
    body["max_tokens"] = min(int(body.get("max_tokens") or s.max_tokens_cap), s.max_tokens_cap)
    return await forward(client, model, f"{s.llm_url.rstrip('/')}/chat/completions", body,
                         request.state.rid, timeout=s.llm_timeout_s)
