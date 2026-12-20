import asyncio
import json

import httpx
import pytest

from engine.api import create_app
from engine.bootstrap import DEMO_TIME, load_evidence
from engine.reasoning import MockProvider

BASE = "/tenants/demo/athletes/athlete-01"
HEADERS = {"X-Demo-Key": "demo-coach-key"}


class Client:
    """ASGI HTTP requests without sockets, including restricted asyncio environments."""

    def __init__(self, app):
        self.app = app

    def request(self, method, path, headers=None, **kwargs):
        async def call():
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=self.app), base_url="http://test"
            ) as client:
                task = asyncio.create_task(
                    client.request(
                        method, path, headers=HEADERS if headers is None else headers, **kwargs
                    )
                )
                try:
                    for _ in range(1000):
                        if task.done():
                            return task.result()
                        await asyncio.sleep(0.01)
                    raise TimeoutError("ASGI request exceeded 10 seconds")
                finally:
                    if not task.done():
                        task.cancel()

        return asyncio.run(call())

    def get(self, path, **kwargs):
        return self.request("GET", path, **kwargs)

    def post(self, path, **kwargs):
        return self.request("POST", path, **kwargs)


@pytest.fixture
def client(tmp_path):
    return Client(create_app(tmp_path / "api.db", clock=lambda: DEMO_TIME, provider=MockProvider()))


def proposal(client):
    r = client.post(BASE + "/decisions")
    assert r.status_code == 201
    assert r.json()["state"] == "PENDING_APPROVAL"
    return r.json()


def review(client, d, operation="approve", headers=None):
    return client.post(
        BASE + "/decisions/" + d["proposal"]["decision_id"] + "/" + operation,
        json={"proposal_fingerprint": d["proposal"]["fingerprint"]},
        headers=headers,
    )


def execution(client, d, key="api-execution", headers=None):
    return client.post(
        BASE + "/decisions/" + d["proposal"]["decision_id"] + "/execute",
        json={"idempotency_key": key, "approval_fingerprint": d["approval"]["fingerprint"]},
        headers=headers,
    )


def test_flagship_correction_http(client):
    assert client.get("/health").json() == {"status": "ok"}
    assert client.get("/ready").status_code == 200
    assert client.get(BASE).json()["name"] == "Alex Synthetic"
    assert client.get(BASE + "/plan").json()["load_kg"] == 100
    context = client.get(BASE + "/observations").json()
    assert context["analytics"]["observations"][0]["value"] == 2400
    d = proposal(client)
    approved = review(client, d)
    assert approved.status_code == 200 and approved.json()["state"] == "APPROVED"
    d = approved.json()
    correction = client.post("/demo/correction")
    assert correction.status_code == 201
    assert execution(client, d).status_code == 409
    assert client.get(BASE + "/plan").json()["version"] == 1
    recorded = client.get(BASE + "/decisions/" + d["proposal"]["decision_id"]).json()
    assert recorded["state"] == "STALE" and recorded["approval"] == d["approval"]
    assert (
        client.get(BASE + "/decisions/" + d["proposal"]["decision_id"] + "/receipt").status_code
        == 404
    )
    assert client.get(BASE + "/evidence/history").json()[0]["import_version"] == 2
    assert client.post(BASE + "/decisions").json()["state"] == "NO_ACTION"


def test_success_replay_and_audit_http(client):
    d = review(client, proposal(client)).json()
    initial = execution(client, d)
    assert initial.status_code == 201
    replay = execution(client, d)
    assert replay.status_code == 200 and replay.json() == initial.json()
    assert client.get(BASE + "/plans").json()[0]["version"] == 2
    assert len(client.get(BASE + "/plans").json()) == 2
    assert (
        client.get(BASE + "/decisions/" + d["proposal"]["decision_id"] + "/receipt").json()
        == initial.json()
    )
    audit = client.get(BASE + "/decisions/" + d["proposal"]["decision_id"] + "/audit").json()
    assert {"execution_success", "idempotent_replay", "approval_recorded"} <= {
        event["event"] for event in audit
    }
    assert client.get(BASE + "/audit?limit=101").status_code == 422


def test_auth_api(client):
    assert client.get(BASE, headers={}).status_code == 401
    assert client.get(BASE, headers={"X-Demo-Key": "fake"}).status_code == 401
    assert client.get(BASE.replace("/demo/", "/other/")).status_code == 403
    d = proposal(client)
    unauthorized = {"X-Demo-Key": "demo-unassigned-key"}
    assert review(client, d, headers=unauthorized).status_code == 403
    d = review(client, d, headers={"X-Demo-Key": "demo-second-key"}).json()
    assert execution(client, d, headers=unauthorized).status_code == 403
    assert client.post(BASE + "/reviewers/coach-2/revoke").status_code == 200
    assert execution(client, d).status_code == 409
    assert client.get(BASE + "/plan").json()["version"] == 1
    assert (
        client.get(
            BASE.replace("/demo/", "/other/") + "/plan", headers={"X-Demo-Key": "other-coach-key"}
        ).json()["version"]
        == 1
    )


def test_api_input_and_history(client):
    initial = load_evidence().model_dump(mode="json")
    assert client.post(BASE + "/evidence", json=initial).status_code == 200
    assert client.post(BASE + "/evidence", json=initial | {"unknown": True}).status_code == 422
    assert (
        client.post(BASE + "/plan", json={"expected_version": 1, "load_kg": "100"}).status_code
        == 422
    )
    assert (
        client.post(BASE + "/plan", json={"expected_version": 1, "load_kg": 97.5}).status_code
        == 201
    )
    assert (
        client.post(BASE + "/plan", json={"expected_version": 1, "load_kg": 95}).status_code == 409
    )
    assert (
        client.post(
            BASE + "/policy",
            json={"expected_version": 1, "increment_kg": 5, "require_measured_velocity": False},
        ).status_code
        == 201
    )
    assert len(client.get(BASE + "/policies").json()) == 2
    assert client.post(BASE + "/evidence", content="x" * 512001).status_code == 413
    assert (
        client.post(
            BASE + "/evidence", content="{", headers=HEADERS | {"Content-Type": "application/json"}
        ).status_code
        == 422
    )
    assert (
        client.post(
            BASE + "/plan",
            content=json.dumps({"expected_version": 2, "load_kg": float("nan")}),
            headers=HEADERS | {"Content-Type": "application/json"},
        ).status_code
        == 422
    )


def test_visual_assets_and_isolated_reset(client):
    index = client.get("/")
    assert index.status_code == 200 and "Performance Decision" in index.text
    js = client.get("/assets/app.js")
    assert js.status_code == 200 and "fetch(" in js.text and ".innerHTML" not in js.text
    assert client.get("/assets/styles.css").status_code == 200
    assert client.get("/openapi.json").status_code == 200
    d = review(client, proposal(client)).json()
    assert client.post("/demo/scenarios/not-supported").status_code == 422
    assert client.post("/demo/scenarios/success", headers={}).status_code == 403
    assert client.post("/demo/scenarios/success").status_code == 201
    assert execution(client, d).status_code == 404
    fresh = proposal(client)
    assert fresh["proposal"]["decision_id"] != d["proposal"]["decision_id"]
    assert execution(client, review(client, fresh).json()).status_code == 201
    assert client.get("/evaluation").status_code == 200
