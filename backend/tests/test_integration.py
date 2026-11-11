import asyncio
import os
import uuid
from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.testclient import TestClient

from app.api import adapter, app, store
from app.domain import DomainError
from app.models import ServiceRequest
from app.store import CAPABILITIES, PROTOCOL_VERSION

pytestmark = pytest.mark.skipif(not os.environ.get("DATABASE_URL"), reason="Requires the Compose PostgreSQL database")


@pytest.fixture(scope="module")
def client():
    with TestClient(app, raise_server_exceptions=False) as instance:
        yield instance


def headers(actor="demo-engineer", key=None):
    return {"Authorization": f"Bearer {actor}", "Idempotency-Key": key or str(uuid.uuid4())}


def proposal(client, actor="demo-engineer", key=None):
    return client.post("/api/v1/requests", headers=headers(actor, key), json={"workspace": "plant-north", "machine_id": "CNC-104", "reason": "Inspect elevated spindle vibration", "intent": "plan_service"})


def test_health_and_schema(client):
    assert client.get("/api/v1/health").json()["database"] == "ready"
    schema = client.get("/openapi.json").json()
    assert len(schema["paths"]) >= 17
    assert "ServiceRequest" in schema["components"]["schemas"]
    assert schema["paths"]["/api/v1/requests"]["post"]["responses"]["422"]["content"]["application/json"]["schema"]["$ref"].endswith("/ErrorResponse")
    assert "RequestRecord" in schema["components"]["schemas"]


def test_authentication_and_tenant_isolation(client):
    assert client.get("/api/v1/workspaces").status_code == 401
    response = client.get("/api/v1/machines?workspace=plant-south", headers=headers())
    assert response.status_code == 403
    assert response.json()["error"]["correlation_id"]
    assert not response.json()["error"]["retryable"]


def test_live_mcp_catalogue_resource_and_prompt(client):
    response = client.get("/api/v1/capabilities?workspace=plant-north", headers=headers())
    assert response.status_code == 200, response.text
    items = response.json()["capabilities"]
    assert {item["name"] for item in items} == set(CAPABILITIES)
    assert all(item["protocol_version"] == PROTOCOL_VERSION for item in items)
    command = next(item for item in items if item["name"] == "decide_work_order")
    assert command["side_effect"]
    resource = client.get("/api/v1/machines/CNC-104/resource?workspace=plant-north", headers=headers())
    assert resource.status_code == 200, resource.text
    assert resource.json()["source"] == "sandbox://north/cnc-104"
    prompt = client.get("/api/v1/machines/CNC-104/prompt?workspace=plant-north", headers=headers())
    assert prompt.status_code == 200, prompt.text
    assert prompt.json()["version"] == "1.0"


def test_preview_does_not_create_order_and_idempotency(client):
    key = str(uuid.uuid4())
    before = len(store.orders("demo-engineer", "plant-north"))
    response = proposal(client, key=key)
    assert response.status_code == 200, response.text
    first = response.json()
    assert "payload_hash" not in first
    assert "idempotency_key" not in first
    assert first["status"] == "pending_approval"
    assert len(store.orders("demo-engineer", "plant-north")) == before
    assert proposal(client, key=key).json()["id"] == first["id"]
    conflict = client.post("/api/v1/requests", headers=headers(key=key), json={"workspace": "plant-north", "machine_id": "ARM-208", "reason": "Inspect elevated spindle vibration", "intent": "plan_service"})
    assert conflict.status_code == 409


def test_atomic_approval_and_replay(client):
    request_id = proposal(client).json()["id"]
    with ThreadPoolExecutor(max_workers=4) as executor:
        rows = list(executor.map(lambda _: store.decide("demo-engineer", "plant-north", request_id, "approve", uuid.uuid4().hex), range(4)))
    assert len({row["data"]["work_order_id"] for row in rows}) == 1
    response = client.post(f"/api/v1/approvals/{request_id}/decision", headers=headers(), json={"workspace": "plant-north", "decision": "approve"})
    assert response.status_code == 200, response.text
    assert response.json()["status"] == "approved"
    conflict = client.post(f"/api/v1/approvals/{request_id}/decision", headers=headers(), json={"workspace": "plant-north", "decision": "reject"})
    assert conflict.status_code == 409, conflict.text


def test_read_only_role_and_owner_boundary(client):
    request_id = proposal(client, "demo-security").json()["id"]
    response = client.post(f"/api/v1/approvals/{request_id}/decision", headers=headers("demo-security"), json={"workspace": "plant-north", "decision": "approve"})
    assert response.status_code == 403
    response = client.get(f"/api/v1/requests/{request_id}?workspace=plant-north", headers=headers())
    assert response.status_code == 404


def test_reject_feedback_history(client):
    request_id = proposal(client).json()["id"]
    response = client.post(f"/api/v1/approvals/{request_id}/decision", headers=headers(), json={"workspace": "plant-north", "decision": "reject"})
    assert response.status_code == 200, response.text
    assert response.json()["status"] == "rejected"
    assert "work_order_id" not in response.json()["data"]
    feedback = client.post(f"/api/v1/requests/{request_id}/feedback?workspace=plant-north", headers=headers(), json={"rating": 4, "reason": "Useful planning context", "unsafe": False})
    assert feedback.json()["saved"]
    history = client.get("/api/v1/history?workspace=plant-north&limit=1", headers=headers()).json()
    assert len(history["requests"]) == 1
    assert client.get("/api/v1/history?workspace=plant-north&limit=1000", headers=headers()).status_code == 422


def test_admin_disable_is_enforced_by_mcp_server(client):
    url = "/api/v1/admin/capabilities/preview_work_order"
    assert client.patch(url, headers=headers(), json={"workspace": "plant-north", "enabled": False}).status_code == 403
    try:
        assert client.patch(url, headers=headers("demo-admin"), json={"workspace": "plant-north", "enabled": False}).status_code == 200
        response = proposal(client)
        assert response.status_code == 409, response.text
    finally:
        client.patch(url, headers=headers("demo-admin"), json={"workspace": "plant-north", "enabled": True})


def test_validation_and_no_stack_trace(client):
    response = client.post("/api/v1/requests", headers=headers(), json={"workspace": "plant-north", "machine_id": "../../secrets", "reason": "x"})
    assert response.status_code == 422
    assert "traceback" not in response.text.lower()
    assert response.headers["X-Correlation-ID"]
    assert response.headers["Cache-Control"] == "no-store"


@pytest.mark.asyncio
async def test_protocol_rejects_malformed_tool_and_cross_plant_resource():
    store.initialize()
    async with adapter.connect("demo-engineer", "plant-north", uuid.uuid4().hex) as client:
        result = await client.call_tool("machine_status", {"unexpected": "bad"})
        assert result.is_error
        with pytest.raises(Exception):
            await client.read_resource("equipment://plant-south/machines/LAT-501")


def test_metric_role_boundary(client):
    assert client.get("/api/v1/metrics", headers=headers()).status_code == 403
    response = client.get("/api/v1/metrics", headers=headers("demo-admin"))
    assert response.status_code == 200
    assert response.json()["metrics"]