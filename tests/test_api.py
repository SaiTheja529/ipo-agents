import time

import pytest
from fastapi.testclient import TestClient

from ipo_agents import api


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(api, "REPORTS", tmp_path)
    monkeypatch.setattr(api, "_slow", lambda fn, *a, **k: fn)  # no demo pauses in tests
    api._runs.clear()
    return TestClient(api.app)


def wait(client, run_id):
    for _ in range(200):
        body = client.get(f"/api/runs/{run_id}").json()
        if body["status"] != "running":
            return body
        time.sleep(0.02)
    raise AssertionError("run did not finish")


def test_demo_ipos_and_estimate(client):
    body = client.get("/api/ipos", params={"demo": True}).json()
    assert [i["name"] for i in body["active"]] == ["Alphaexample Foods Ltd", "Betasample Motors Ltd"]
    assert body["active"][0]["gmp_pct"] == 18.0
    assert body["estimate"] == {"searches_max": 32, "model_calls_max": 23}  # no RHP search in demo


def test_demo_run_end_to_end(client):
    run_id = client.post("/api/runs", json={"demo": True}).json()["id"]
    body = wait(client, run_id)
    assert body["status"] == "done", body["error"]
    result = body["result"]
    assert result["pick"] == "Alphaexample Foods Ltd" and result["counter"]
    assert result["case_for"] and sum(result["weights"].values()) == 100
    assert result["evaluations"][0]["verified"]["demand"][0]["reason"]
    top = result["evaluations"][0]
    assert top["rejected"] == 1 and top["confidence"] == "medium" and top["stage"].startswith("provisional")
    assert all("999" in f["claim"] for fs in top["dropped"].values() for f in fs)
    steps = {(e["ipo"], e["step"]) for e in body["events"] if e["type"] == "step" and e["status"] == "done"}
    assert ("Betasample Motors Ltd", "checker") in steps and ("Alphaexample Foods Ltd", "red_flags") in steps
    assert [r["id"] for r in client.get("/api/reports").json()] == [run_id]
    assert client.get(f"/api/reports/{run_id}").json()["pick"] == "Alphaexample Foods Ltd"


def test_report_ids_cannot_escape_folder(client):
    assert client.get("/api/reports/..%2Fsecret").status_code in (400, 404)
    assert client.get("/api/reports/missing").status_code == 404


def test_live_page_failure_is_reported(client, monkeypatch):
    def broken(url, day):
        raise ConnectionError("site down")
    monkeypatch.setattr(api, "load_url", broken)
    api._page_cache.clear()
    response = client.get("/api/ipos")
    assert response.status_code == 502 and "site down" in response.json()["detail"]


def test_password_required_when_set(client, monkeypatch):
    monkeypatch.setenv("APP_PASSWORD", "s3cret")
    assert client.get("/api/config").status_code == 401
    assert client.get("/api/config", headers={"X-App-Password": "wrong"}).status_code == 401
    assert client.get("/api/config", headers={"X-App-Password": "s3cret"}).status_code == 200


def test_no_password_when_unset(client, monkeypatch):
    monkeypatch.delenv("APP_PASSWORD", raising=False)
    assert client.get("/api/config").status_code == 200


def test_cors_allows_only_matching_site(monkeypatch):
    import importlib
    monkeypatch.setenv("CORS_ORIGIN_REGEX", r"https://.*ipo-agents\.amplify\.app")
    monkeypatch.setenv("APP_PASSWORD", "s3cret")
    fresh = importlib.reload(api)
    try:
        c = TestClient(fresh.app)
        site = "https://abc--ipo-agents.amplify.app"
        pre = c.options("/api/config", headers={"Origin": site, "Access-Control-Request-Method": "GET",
                                                 "Access-Control-Request-Headers": "x-app-password"})
        assert pre.status_code == 200 and pre.headers["access-control-allow-origin"] == site
        denied = c.get("/api/config", headers={"Origin": site})
        assert denied.status_code == 401 and denied.headers["access-control-allow-origin"] == site
        other = c.get("/api/config", headers={"Origin": "https://evil.example", "X-App-Password": "s3cret"})
        assert "access-control-allow-origin" not in other.headers
    finally:
        monkeypatch.delenv("CORS_ORIGIN_REGEX")
        importlib.reload(api)
