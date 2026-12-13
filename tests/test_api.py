import pytest
from fastapi.testclient import TestClient

from dropradar.config import path

pytestmark = pytest.mark.skipif(not (path("models_dir") / "model.pkl").exists(),
                                reason="нет демо-модели: python -m dropradar demo")


@pytest.fixture(scope="module")
def client():
    from dropradar.api.app import app

    with TestClient(app) as c:
        yield c


def test_endpoints(client):
    s = client.get("/api/stats").json()
    assert s["accounts_checked"] > 1000 and s["networks"] > 0
    g = client.get("/api/graph").json()
    assert len(g["nodes"]) > 1000 and len(g["edges"]) > 1000
    ex = client.get("/api/example").json()
    assert ex["flows"] and ex["members"]
    a = client.get(f"/api/accounts/{ex['members'][0]['id']}").json()
    assert a["risk"] >= 50 and a["reasons"]
    assert client.get("/api/accounts/nope").status_code == 404
    m = client.get("/api/metrics").json()
    assert len(m["demo"]["curve"]) == 101


def test_inject_and_reset(client):
    before = client.get("/api/stats").json()
    r = client.post("/api/scenario/inject", json={"pattern": "fan_in"}).json()
    assert r["total"] == 1 and r["transactions"] > 5
    after = client.get("/api/stats").json()
    assert after["version"] > before["version"] and after["injected"] == 1
    assert client.post("/api/scenario/inject", json={"pattern": "xxx"}).status_code == 400
    s = client.post("/api/scenario/reset").json()
    assert s["injected"] == 0
