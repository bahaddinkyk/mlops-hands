"""AI Gateway testleri: arka uclar httpx.MockTransport ile taklit edilir, ag gerekmez."""
import httpx
import pytest
from fastapi.testclient import TestClient
from platform_gateway import app as gw  # conftest.py modulu yukler

PREDICT = {"Authorization": "Bearer demo-predict-key"}
CHAT = {"x-api-key": "demo-chat-key"}
ADMIN = {"Authorization": "Bearer demo-admin-key"}
ROW = {"alcohol": 13.2}


def backend(request: httpx.Request) -> httpx.Response:
    if request.url.path == "/health":
        return httpx.Response(200, json={"status": "ok"})
    if request.url.path == "/predict":
        import json
        return httpx.Response(200, json={"predictions": [1] * len(json.loads(request.content))})
    if request.url.path == "/v2/models/wine-sklearn/ready":
        return httpx.Response(200)
    if request.url.path == "/v2/models/wine-sklearn/infer":
        import json
        inp = json.loads(request.content)["inputs"][0]
        n, f = inp["shape"]
        assert inp["name"] == "X" and inp["datatype"] == "FP64" and len(inp["data"]) == n * f
        return httpx.Response(200, json={"model_name": "wine-sklearn", "outputs": [
            {"name": "predict", "shape": [n, 1], "datatype": "INT64", "data": [2] * n}]})
    if request.url.path.endswith("/chat/completions"):
        import json
        body = json.loads(request.content)
        return httpx.Response(200, json={"choices": [{"message": {"content": "merhaba"}}],
                                         "echo_max_tokens": body["max_tokens"]})
    return httpx.Response(404)


@pytest.fixture()
def client():
    gw.app.state.http = httpx.AsyncClient(transport=httpx.MockTransport(backend))
    gw.app.state.limiter = gw.RateLimiter()
    gw.app.state.breaker = gw.CircuitBreaker(3, 15)  # testler birbirinin devre durumunu etkilemesin
    with TestClient(gw.app) as c:
        yield c
    gw.app.state.http = None


def test_anahtarsiz_istek_reddedilir(client):
    assert client.post("/v1/models/wine-classifier/predict", json=[ROW]).status_code == 401


def test_gecersiz_anahtar_reddedilir(client):
    r = client.post("/v1/models/wine-classifier/predict", json=[ROW],
                    headers={"Authorization": "Bearer yanlis"})
    assert r.status_code == 401


def test_predict_yonlendirilir_ve_istek_kimligi_doner(client):
    r = client.post("/v1/models/wine-classifier/predict", json=[ROW, ROW], headers=PREDICT)
    assert r.status_code == 200
    assert r.json() == {"predictions": [1, 1]}
    assert r.headers["x-request-id"]


def test_rol_yoksa_403(client):
    r = client.post("/v1/chat/completions", headers=PREDICT,
                    json={"model": "qwen2.5:0.5b", "messages": []})
    assert r.status_code == 403


def test_izinsiz_model_403(client):
    r = client.post("/v1/models/baska-model/predict", json=[ROW], headers=CHAT)
    assert r.status_code == 403


def test_bilinmeyen_model_404(client):
    r = client.post("/v1/models/yok/predict", json=[ROW], headers=ADMIN)
    assert r.status_code == 404


def test_batch_siniri_413(client):
    r = client.post("/v1/models/wine-classifier/predict", json=[ROW] * 101, headers=PREDICT)
    assert r.status_code == 413


def test_bos_govde_422(client):
    assert client.post("/v1/models/wine-classifier/predict", json=[], headers=PREDICT).status_code == 422


def test_chat_max_tokens_sinirlanir(client):
    r = client.post("/v1/chat/completions", headers=CHAT,
                    json={"model": "qwen2.5:0.5b", "messages": [], "max_tokens": 9999})
    assert r.status_code == 200
    assert r.json()["echo_max_tokens"] == 512


def test_hiz_siniri_429(client):
    for _ in range(30):
        assert client.post("/v1/chat/completions", headers=CHAT,
                           json={"model": "qwen2.5:0.5b", "messages": []}).status_code == 200
    r = client.post("/v1/chat/completions", headers=CHAT,
                    json={"model": "qwen2.5:0.5b", "messages": []})
    assert r.status_code == 429
    assert r.headers["retry-after"] == "60"


def test_arka_uc_coktuyse_502(client):
    def broken(_):
        raise httpx.ConnectError("yok")
    gw.app.state.http = httpx.AsyncClient(transport=httpx.MockTransport(broken))
    r = client.post("/v1/models/wine-classifier/predict", json=[ROW], headers=PREDICT)
    assert r.status_code == 502


def test_model_listesi_anahtara_gore_filtrelenir(client):
    ids = [m["id"] for m in client.get("/v1/models", headers=PREDICT).json()["data"]]
    assert ids == ["wine-classifier", "wine-sklearn"]


def test_readyz_ve_metrikler(client):
    assert client.get("/readyz").json()["ready"] is True
    client.post("/v1/models/wine-classifier/predict", json=[ROW], headers=PREDICT)
    text = client.get("/metrics").text
    assert 'gateway_requests_total{model="wine-classifier"' in text


# --------------------------------------------------------------------------- devre kesici
class FakeClock:
    def __init__(self) -> None:
        self.t = 1000.0

    def __call__(self) -> float:
        return self.t


@pytest.fixture()
def breaker_client():
    """Arka ucu istege gore bozup duzeltebilen, saati elle ilerletilen istemci."""
    state = {"up": False, "calls": 0}

    def backend_switch(request: httpx.Request) -> httpx.Response:
        state["calls"] += 1
        if not state["up"]:
            raise httpx.ConnectError("kapali")
        import json
        return httpx.Response(200, json={"predictions": [1] * len(json.loads(request.content))})

    clock = FakeClock()
    gw.app.state.http = httpx.AsyncClient(transport=httpx.MockTransport(backend_switch))
    gw.app.state.limiter = gw.RateLimiter()
    gw.app.state.breaker = gw.CircuitBreaker(failures=3, cooldown_s=15, clock=clock)
    with TestClient(gw.app) as c:
        yield c, state, clock
    gw.app.state.http = None
    gw.app.state.breaker = gw.CircuitBreaker(3, 15)


def _predict(c):
    return c.post("/v1/models/wine-classifier/predict", json=[ROW], headers=PREDICT)


def test_devre_3_hatadan_sonra_acilir_ve_arka_uca_gitmez(breaker_client):
    c, state, _ = breaker_client
    assert [_predict(c).status_code for _ in range(3)] == [502, 502, 502]
    assert state["calls"] == 3
    r = _predict(c)
    assert r.status_code == 503
    assert int(r.headers["retry-after"]) >= 1
    assert state["calls"] == 3  # acik devre arka uca istek gondermedi


def test_devre_sure_dolunca_deneme_istegiyle_kapanir(breaker_client):
    c, state, clock = breaker_client
    for _ in range(3):
        _predict(c)
    assert _predict(c).status_code == 503
    state["up"] = True          # arka uc duzeldi
    clock.t += 16               # bekleme suresi doldu -> yari acik
    assert _predict(c).status_code == 200
    assert _predict(c).status_code == 200  # devre kapandi, normal akis
    assert "gateway_circuit_open{model=\"wine-classifier\"} 0.0" in c.get("/metrics").text


def test_yari_acikta_deneme_basarisizsa_devre_yeniden_acilir(breaker_client):
    c, state, clock = breaker_client
    for _ in range(3):
        _predict(c)
    clock.t += 16
    assert _predict(c).status_code == 502   # deneme istegi gitti, yine hata
    calls = state["calls"]
    assert _predict(c).status_code == 503   # devre hemen yeniden acildi
    assert state["calls"] == calls


def test_ekip_bahaddin_anahtari_tanimli():
    import hashlib
    keys = {k.name: k for k in gw.app.state.settings.keys}
    assert "ekip-bahaddin" in keys
    assert keys["ekip-bahaddin"].roles == {"predict"}
    assert keys["ekip-bahaddin"].sha256 != hashlib.sha256(b"").hexdigest()


# --------------------------------------------------------------------------- KServe V2 arka ucu
FULL_ROW = {"alcohol": 14.23, "malic_acid": 1.71, "ash": 2.43, "alcalinity_of_ash": 15.6,
            "magnesium": 127, "total_phenols": 2.8, "flavanoids": 3.06, "nonflavanoid_phenols": 0.28,
            "proanthocyanins": 2.29, "color_intensity": 5.64, "hue": 1.04,
            "od280_od315_of_diluted_wines": 3.92, "proline": 1065}


def test_v2_arka_uc_ayni_govdeyle_cagrilir(client):
    r = client.post("/v1/models/wine-sklearn/predict", json=[FULL_ROW, FULL_ROW], headers=PREDICT)
    assert r.status_code == 200
    assert r.json() == {"predictions": [2, 2]}


def test_v2_eksik_ozellik_422(client):
    r = client.post("/v1/models/wine-sklearn/predict", json=[ROW], headers=PREDICT)
    assert r.status_code == 422
    assert "eksik ozellik" in r.json()["detail"]


def test_v2_istek_donusumu_ozellik_sirasini_korur():
    cfg = {"features": ["b", "a"], "input_name": "X", "datatype": "FP64"}
    req = gw.to_v2_request([{"a": 1, "b": 2}, {"a": 3, "b": 4}], cfg)
    assert req["inputs"][0]["shape"] == [2, 2]
    assert req["inputs"][0]["data"] == [2.0, 1.0, 4.0, 3.0]


def test_v2_bozuk_yanit_502():
    with pytest.raises(gw.HTTPException) as e:
        gw.from_v2_response({"yanlis": 1})
    assert e.value.status_code == 502


# --------------------------------------------------------------------------- LLM ayarlari
def test_llm_modelleri_ortam_degiskeniyle_ezilir(monkeypatch):
    monkeypatch.setenv("LLM_MODELS", "qwen,granite")
    s = gw.load_settings()
    assert s.llm_models == {"qwen", "granite"}
    assert s.llm_timeout_s == 60


def test_chat_istegi_llm_zaman_asimiyla_gider(client):
    seen = {}

    def llm(request: httpx.Request) -> httpx.Response:
        seen["timeout"] = request.extensions.get("timeout")
        return httpx.Response(200, json={"choices": []})

    gw.app.state.http = httpx.AsyncClient(timeout=3, transport=httpx.MockTransport(llm))
    r = client.post("/v1/chat/completions", headers=CHAT, json={"model": "qwen2.5:0.5b", "messages": []})
    assert r.status_code == 200
    assert seen["timeout"]["read"] == 60


# --------------------------------------------------------------------------- L2 / L5 / L9
import dataclasses  # noqa: E402


@pytest.fixture()
def llm_client():
    """LLM arka ucunu taklit eder; cagrilari ve gelen model adlarini kaydeder."""
    state = {"calls": [], "down": set()}

    def llm(request: httpx.Request) -> httpx.Response:
        import json
        body = json.loads(request.content)
        state["calls"].append(body["model"])
        if body["model"] in state["down"]:
            return httpx.Response(503, json={"error": "down"})
        return httpx.Response(200, json={"choices": [{"message": {"content": "ok"}}],
                                         "usage": {"prompt_tokens": 10, "completion_tokens": 5}})

    old = gw.app.state.settings
    gw.app.state.settings = dataclasses.replace(
        old, llm_models={"small-m", "large-m"},
        llm_router={"alias": "auto", "small": "small-m", "large": "large-m",
                    "max_chars_small": 20, "large_keywords": ["analiz"]},
        llm_fallbacks={"large-m": "small-m"}, llm_cache_ttl_s=60,
        llm_prices={"small-m": {"input_per_1k": 1.0, "output_per_1k": 2.0}})
    gw.app.state.cache = gw.TTLCache()
    gw.app.state.http = httpx.AsyncClient(transport=httpx.MockTransport(llm))
    gw.app.state.limiter = gw.RateLimiter()
    gw.app.state.breaker = gw.CircuitBreaker(3, 15)
    with TestClient(gw.app) as c:
        yield c, state
    gw.app.state.settings = old
    gw.app.state.http = None


def _chat(c, content, temperature=None):
    body = {"model": "auto", "messages": [{"role": "user", "content": content}]}
    if temperature is not None:
        body["temperature"] = temperature
    return c.post("/v1/chat/completions", headers=ADMIN, json=body)


def test_router_kisa_istemi_kucuk_modele_gonderir(llm_client):
    c, state = llm_client
    r = _chat(c, "merhaba")
    assert r.status_code == 200 and r.headers["x-gateway-model"] == "small-m"
    assert state["calls"] == ["small-m"]


def test_router_uzun_ya_da_anahtar_kelimeli_istemi_buyuk_modele_gonderir(llm_client):
    c, state = llm_client
    assert _chat(c, "bu cok uzun bir istem metnidir").headers["x-gateway-model"] == "large-m"
    assert _chat(c, "analiz et").headers["x-gateway-model"] == "large-m"
    assert 'gateway_route_total{alias="auto",model="large-m",reason="keyword"}' in c.get("/metrics").text


def test_buyuk_model_duserse_yedek_modele_gecer(llm_client):
    c, state = llm_client
    state["down"].add("large-m")
    r = _chat(c, "analiz et")
    assert r.status_code == 200
    assert r.headers["x-gateway-model"] == "small-m" and r.headers["x-gateway-fallback"] == "1"
    assert state["calls"] == ["large-m", "small-m"]


def test_temperature_sifirsa_onbellekten_doner(llm_client):
    c, state = llm_client
    assert _chat(c, "selam", temperature=0).headers["x-cache"] == "MISS"
    r = _chat(c, "selam", temperature=0)
    assert r.headers["x-cache"] == "HIT" and r.json()["choices"][0]["message"]["content"] == "ok"
    assert state["calls"] == ["small-m"]          # ikinci istek arka uca gitmedi
    assert _chat(c, "selam").headers["x-cache"] == "BYPASS"  # temperature yok -> onbellek yok


def _metric(text: str, prefix: str) -> float:
    return sum(float(line.rsplit(" ", 1)[1]) for line in text.splitlines() if line.startswith(prefix))


def test_token_ve_maliyet_metrikleri(llm_client):
    c, _ = llm_client
    out_tok = 'gateway_tokens_total{direction="output",model="small-m",tenant="platform-admin"}'
    cost = 'gateway_cost_usd_total{model="small-m",tenant="platform-admin"}'
    before = c.get("/metrics").text
    _chat(c, "selam")
    after = c.get("/metrics").text
    assert _metric(after, out_tok) - _metric(before, out_tok) == 5
    # 10 girdi * 1$/1K + 5 cikti * 2$/1K = 0.02 $
    assert abs((_metric(after, cost) - _metric(before, cost)) - 0.02) < 1e-9


def test_baglanti_hatasinda_tekrar_dener(client):
    calls = {"n": 0}

    def flaky(request: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        if calls["n"] == 1:
            raise httpx.ConnectError("ilk deneme")
        import json
        return httpx.Response(200, json={"predictions": [1] * len(json.loads(request.content))})

    old = gw.app.state.settings
    gw.app.state.settings = dataclasses.replace(old, retries=1)
    gw.app.state.http = httpx.AsyncClient(transport=httpx.MockTransport(flaky))
    try:
        r = client.post("/v1/models/wine-classifier/predict", json=[ROW], headers=PREDICT)
    finally:
        gw.app.state.settings = old
    assert r.status_code == 200 and calls["n"] == 2


def test_ttl_onbellek_suresi_dolunca_bosalir():
    clock = FakeClock()
    cache = gw.TTLCache(clock=clock)
    cache.set("k", 1, ttl=10)
    assert cache.get("k") == 1
    clock.t += 11
    assert cache.get("k") is None
