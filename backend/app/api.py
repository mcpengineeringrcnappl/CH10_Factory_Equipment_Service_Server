import json
import logging
import os
import time
import uuid
from contextlib import asynccontextmanager
from typing import Annotated, Literal

import psycopg
from fastapi import Depends, FastAPI, Header, Query, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from opentelemetry.sdk.metrics import MeterProvider
from opentelemetry.sdk.metrics.export import InMemoryMetricReader
from opentelemetry.sdk.trace import TracerProvider

from .domain import DomainError, Principal, authenticate, authorize
from .maintenance_agent import MaintenanceAgent
from .mcp_adapter import MCPAdapter
from .models import (ApprovalDecision, CapabilityUpdate, ErrorResponse, Feedback,
                     Machine, RequestHistory, RequestRecord, ServiceRequest)
from .store import CAPABILITIES, PROTOCOL_VERSION, Store

store = Store(os.environ.get("DATABASE_URL", "postgresql://factory:factory@localhost:5432/factory"))
traces = TracerProvider()
tracer = traces.get_tracer("factory-equipment", "1.0.0")
reader = InMemoryMetricReader()
meters = MeterProvider(metric_readers=[reader])
meter = meters.get_meter("factory-equipment")
requests_counter = meter.create_counter("factory.http.requests")
latency = meter.create_histogram("factory.http.duration", unit="ms")
adapter = MCPAdapter(store, tracer)
agent = MaintenanceAgent(adapter)
logger = logging.getLogger("uvicorn.error")


@asynccontextmanager
async def lifespan(app: FastAPI):
    store.initialize()
    yield
    meters.shutdown()
    traces.shutdown()


app = FastAPI(title="Factory Equipment Service API", version="1.0.0", lifespan=lifespan,
              responses={code: {"model": ErrorResponse, "description": description} for code, description in {
                  400: "Invalid operation", 401: "Demo identity required", 403: "Policy denied access",
                  404: "Permitted record not found", 409: "State, idempotency or capability conflict",
                  422: "Documented request contract not satisfied", 500: "Safe internal error",
                  502: "MCP provider contract mismatch", 503: "Retryable dependency failure"}.items()},
              description="Chapter 10 synthetic manufacturing lab. Use a documented demo bearer identity. Planning records never operate equipment. MCP SDK 2.3.0, stdio transport, protocol 2026-07-28.")
security = HTTPBearer(auto_error=False)
Workspace = Annotated[Literal["plant-north", "plant-south"], Query()]


def principal(credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(security)]) -> Principal:
    return authenticate(credentials.credentials if credentials else "")


Identity = Annotated[Principal, Depends(principal)]


def trace_id(request: Request) -> str:
    return request.state.trace_id


def error_response(request, category, message, status, retryable=False):
    correlation = getattr(request.state, "trace_id", uuid.uuid4().hex)
    return JSONResponse(status_code=status, content={"error": {"category": category, "message": message, "retryable": retryable, "correlation_id": correlation}}, headers={"Cache-Control": "no-store", "X-Correlation-ID": correlation})


@app.middleware("http")
async def observe(request: Request, call_next):
    started = time.monotonic()
    with tracer.start_as_current_span("http.request") as span:
        request.state.trace_id = format(span.get_span_context().trace_id, "032x")
        response = await call_next(request)
        route = request.scope.get("route")
        path = route.path if route else "unmatched"
        attributes = {"http.request.method": request.method, "http.route": path, "http.response.status_code": response.status_code}
        for key, value in attributes.items():
            span.set_attribute(key, value)
        elapsed = (time.monotonic() - started) * 1000
        requests_counter.add(1, attributes)
        latency.record(elapsed, attributes)
        response.headers["X-Correlation-ID"] = request.state.trace_id
        response.headers["Cache-Control"] = "no-store"
        logger.info(json.dumps({"event": "http.completed", "method": request.method, "route": path, "status": response.status_code, "duration_ms": round(elapsed), "correlation_id": request.state.trace_id}))
        return response


@app.exception_handler(DomainError)
async def domain_error(request: Request, error: DomainError):
    return error_response(request, error.category, error.message, error.status, error.status == 503)


@app.exception_handler(RequestValidationError)
async def validation_error(request: Request, error: RequestValidationError):
    return error_response(request, "validation", "Request fields do not match the documented API contract.", 422)


@app.exception_handler(psycopg.Error)
async def database_error(request: Request, error: psycopg.Error):
    return error_response(request, "dependency_unavailable", "Database is unavailable; retry with the same idempotency key.", 503, True)


@app.exception_handler(Exception)
async def internal_error(request: Request, error: Exception):
    logger.error(json.dumps({"event": "request.failed", "correlation_id": getattr(request.state, "trace_id", "unknown"), "type": type(error).__name__}))
    return error_response(request, "internal", "Request could not be completed. Consult the correlation ID.", 500)


@app.get("/health/live", tags=["Operations"], summary="Process liveness")
def live() -> dict:
    return {"status": "alive"}


@app.get("/api/v1/health", tags=["Operations"], summary="Database readiness and configured MCP baseline")
def health() -> dict:
    with store.connect() as conn:
        conn.execute("SELECT 1")
    return {"status": "ready", "database": "ready", "mcp": "on-demand stdio sessions", "protocol_version": PROTOCOL_VERSION, "synthetic": True}


@app.get("/api/v1/workspaces", tags=["Identity"], summary="List only the current identity's authorized plants")
def workspaces(identity: Identity) -> dict:
    return {"actor": identity.actor, "role": identity.role, "workspaces": [{"id": item, "name": "North Works" if item == "plant-north" else "South Works"} for item in identity.workspaces]}


@app.get("/api/v1/machines", tags=["Equipment"], summary="Read equipment through the official MCP client")
async def machines(workspace: Workspace, identity: Identity, request: Request) -> dict:
    async with adapter.connect(identity.actor, workspace, trace_id(request)) as client:
        result = await adapter.invoke(client, identity.actor, workspace, "list_machines", {}, trace_id(request))
    return {"machines": [Machine.model_validate(item).model_dump() for item in result["machines"]], "source": "MCP list_machines", "protocol_version": PROTOCOL_VERSION}


@app.get("/api/v1/machines/{machine_id}/resource", tags=["Equipment"], summary="Read the machine's scoped MCP resource", response_model=Machine)
async def resource(machine_id: str, workspace: Workspace, identity: Identity, request: Request):
    store.machine(identity.actor, workspace, machine_id, "machine_resource")
    return Machine.model_validate(await adapter.read_resource(identity.actor, workspace, machine_id, trace_id(request)))


@app.get("/api/v1/machines/{machine_id}/prompt", tags=["Equipment"], summary="Retrieve the versioned MCP maintenance prompt")
async def prompt(machine_id: str, workspace: Workspace, identity: Identity, request: Request) -> dict:
    store.machine(identity.actor, workspace, machine_id, "maintenance_brief")
    return await adapter.prompt(identity.actor, workspace, machine_id, trace_id(request))


@app.get("/api/v1/capabilities", tags=["MCP"], summary="Discover approved tools, resource templates and prompts from the live server")
async def capabilities(workspace: Workspace, identity: Identity, request: Request) -> dict:
    return {"server": "Factory Equipment Service", "owner": "Plant reliability engineering", "transport": "stdio", "sdk": "mcp-python 2.3.0", "capabilities": await adapter.catalogue(identity.actor, workspace, trace_id(request))}


@app.post("/api/v1/requests", tags=["Workflow"], response_model=RequestRecord, response_model_exclude_none=True, summary="Inspect a machine or preview service; never create a work order here")
async def create_request(payload: ServiceRequest, identity: Identity, request: Request,
                         idempotency_key: Annotated[str, Header(min_length=8, max_length=128)]) -> dict:
    authorize(identity, payload.workspace)
    old = store.existing(identity.actor, payload.workspace, idempotency_key, payload.model_dump())
    if old:
        return jsonable_encoder(old)
    result = await agent.run(identity.actor, payload, trace_id(request))
    result["protocol_version"] = PROTOCOL_VERSION
    return jsonable_encoder(store.save_request(identity.actor, payload.model_dump(), idempotency_key, result, trace_id(request)))


@app.get("/api/v1/requests/{request_id}", tags=["Workflow"], response_model=RequestRecord, response_model_exclude_none=True, summary="Get an owned request and its structured result")
def get_request(request_id: str, workspace: Workspace, identity: Identity) -> dict:
    return jsonable_encoder(store.request(identity.actor, workspace, request_id))


@app.post("/api/v1/approvals/{approval_id}/decision", tags=["Approval"], response_model=RequestRecord, response_model_exclude_none=True, summary="Explicitly approve or reject; repeats cannot duplicate a work order")
async def decision(approval_id: str, payload: ApprovalDecision, identity: Identity, request: Request) -> dict:
    store.guard(identity.actor, payload.workspace, "decide_work_order", write=True)
    async with adapter.connect(identity.actor, payload.workspace, trace_id(request)) as client:
        return await adapter.invoke(client, identity.actor, payload.workspace, "decide_work_order", {"request_id": approval_id, "decision": payload.decision}, trace_id(request))


@app.get("/api/v1/history", tags=["History"], response_model=RequestHistory, response_model_exclude_none=True, summary="Get a bounded page of this identity's plant requests")
def history(workspace: Workspace, identity: Identity, limit: Annotated[int, Query(ge=1, le=50)] = 20,
            offset: Annotated[int, Query(ge=0, le=10000)] = 0) -> dict:
    return {"requests": jsonable_encoder(store.history(identity.actor, workspace, limit, offset)), "limit": limit, "offset": offset}


@app.get("/api/v1/work-orders", tags=["History"], summary="Read the plant's most recent 100 planning work orders")
def orders(workspace: Workspace, identity: Identity) -> dict:
    return {"work_orders": jsonable_encoder(store.orders(identity.actor, workspace))}


@app.get("/api/v1/audit", tags=["History"], summary="Read the identity's most recent 100 audit events")
def audit(workspace: Workspace, identity: Identity) -> dict:
    return {"events": jsonable_encoder(store.audit_events(identity.actor, workspace))}


@app.post("/api/v1/requests/{request_id}/feedback", tags=["Feedback"], summary="Rate or flag an owned workflow result")
def feedback(request_id: str, payload: Feedback, workspace: Workspace, identity: Identity, request: Request) -> dict:
    return store.feedback(identity.actor, workspace, request_id, payload.model_dump(), trace_id(request))


@app.get("/api/v1/admin/capabilities", tags=["Administration"], summary="Get enabled/disabled capability configuration (administrator only)")
def configurations(workspace: Workspace, identity: Identity) -> dict:
    authorize(identity, workspace)
    if identity.role != "administrator":
        raise DomainError("forbidden", "Only administrators can inspect server configuration.", 403)
    config = store.configurations(identity.actor, workspace)
    return {"capabilities": [{"name": name, "kind": meta[0], "description": meta[1], "enabled": config[name], "side_effect": meta[2]} for name, meta in CAPABILITIES.items()]}


@app.patch("/api/v1/admin/capabilities/{name}", tags=["Administration"], summary="Enable/disable a registered capability within one plant")
def configure(name: str, payload: CapabilityUpdate, identity: Identity, request: Request) -> dict:
    return store.configure(identity.actor, payload.workspace, name, payload.enabled, trace_id(request))


@app.get("/api/v1/metrics", tags=["Operations"], summary="Inspect local OpenTelemetry HTTP counters and latency aggregations (administrator only)")
def metrics(identity: Identity) -> dict:
    if identity.role != "administrator":
        raise DomainError("forbidden", "Only administrators can inspect metrics.", 403)
    data = reader.get_metrics_data()
    result = []
    for resource_metrics in data.resource_metrics if data else []:
        for scope in resource_metrics.scope_metrics:
            for metric in scope.metrics:
                result.append({"name": metric.name, "unit": metric.unit, "points": [{"attributes": dict(point.attributes), "value": getattr(point, "value", None), "count": getattr(point, "count", None), "sum": getattr(point, "sum", None)} for point in metric.data.data_points]})
    return {"metrics": result, "exporter": "local in-memory; no external telemetry"}