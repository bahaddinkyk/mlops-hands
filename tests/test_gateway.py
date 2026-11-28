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
    assert ids == ["wine-classifier"]


def test_readyz_ve_metrikler(client):
    assert client.get("/readyz").json()["ready"] is True
    client.post("/v1/models/wine-classifier/predict", json=[ROW], headers=PREDICT)
    text = client.get("/metrics").text
    assert 'gateway_requests_total{model="wine-classifier"' in text
