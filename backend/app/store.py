import hashlib
import json
import uuid

import psycopg
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from .domain import DomainError, authenticate, authorize, machine_fixtures

CAPABILITIES = {
    "list_machines": ("tool", "Read scoped machine inventory", False),
    "machine_status": ("tool", "Read machine, sensor and production context", False),
    "preview_work_order": ("tool", "Validate a maintenance proposal without side effects", False),
    "decide_work_order": ("tool", "Approve or reject an owned planning proposal atomically", True),
    "machine_resource": ("resource", "Read a scoped machine resource with source and freshness", False),
    "maintenance_brief": ("prompt", "Reviewed maintenance briefing template v1.0", False),
}
PROTOCOL_VERSION = "2026-07-28"


class Store:
    def __init__(self, dsn: str):
        self.dsn = dsn

    def connect(self):
        return psycopg.connect(self.dsn, row_factory=dict_row, connect_timeout=3,
                               options="-c statement_timeout=5000 -c lock_timeout=3000")

    def initialize(self):
        with self.connect() as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS factory_machines (
                    id text PRIMARY KEY, workspace text NOT NULL, data jsonb NOT NULL);
                CREATE TABLE IF NOT EXISTS factory_capabilities (
                    workspace text NOT NULL, name text NOT NULL, enabled boolean NOT NULL DEFAULT true,
                    PRIMARY KEY(workspace,name));
                CREATE TABLE IF NOT EXISTS factory_requests (
                    id text PRIMARY KEY, actor text NOT NULL, workspace text NOT NULL,
                    idempotency_key text NOT NULL, payload_hash text NOT NULL,
                    status text NOT NULL, data jsonb NOT NULL, trace_id text NOT NULL,
                    created_at timestamptz NOT NULL DEFAULT now(),
                    UNIQUE(actor,workspace,idempotency_key));
                CREATE TABLE IF NOT EXISTS factory_orders (
                    id text PRIMARY KEY, request_id text NOT NULL UNIQUE REFERENCES factory_requests(id),
                    workspace text NOT NULL, machine_id text NOT NULL REFERENCES factory_machines(id),
                    data jsonb NOT NULL, created_at timestamptz NOT NULL DEFAULT now());
                CREATE TABLE IF NOT EXISTS factory_audit (
                    id bigserial PRIMARY KEY, actor text NOT NULL, workspace text NOT NULL,
                    action text NOT NULL, resource text NOT NULL, decision text NOT NULL,
                    trace_id text NOT NULL, created_at timestamptz NOT NULL DEFAULT now());
                CREATE TABLE IF NOT EXISTS factory_feedback (
                    request_id text NOT NULL REFERENCES factory_requests(id), actor text NOT NULL,
                    data jsonb NOT NULL, created_at timestamptz NOT NULL DEFAULT now(),
                    PRIMARY KEY(request_id, actor));
            """)
            for machine in machine_fixtures():
                conn.execute("INSERT INTO factory_machines VALUES (%s,%s,%s) ON CONFLICT DO NOTHING",
                             (machine["id"], machine["workspace"], Jsonb(machine)))
            for workspace in ("plant-north", "plant-south"):
                for name in CAPABILITIES:
                    conn.execute("INSERT INTO factory_capabilities(workspace,name) VALUES (%s,%s) ON CONFLICT DO NOTHING", (workspace, name))

    def guard(self, actor: str, workspace: str, capability: str | None = None, *, write=False):
        principal = authenticate(actor)
        authorize(principal, workspace, write=write)
        if capability:
            with self.connect() as conn:
                row = conn.execute("SELECT enabled FROM factory_capabilities WHERE workspace=%s AND name=%s", (workspace, capability)).fetchone()
            if not row or not row["enabled"]:
                raise DomainError("capability_disabled", "This plant capability is disabled by an administrator.", 409)
        return principal

    def machines(self, actor: str, workspace: str):
        self.guard(actor, workspace, "list_machines")
        with self.connect() as conn:
            rows = conn.execute("SELECT data FROM factory_machines WHERE workspace=%s ORDER BY id", (workspace,)).fetchall()
        return [row["data"] for row in rows]

    def machine(self, actor: str, workspace: str, machine_id: str, capability="machine_status"):
        self.guard(actor, workspace, capability)
        with self.connect() as conn:
            row = conn.execute("SELECT data FROM factory_machines WHERE id=%s AND workspace=%s", (machine_id, workspace)).fetchone()
        if not row:
            raise DomainError("not_found", "Machine not found in this plant.", 404)
        return row["data"]

    @staticmethod
    def digest(payload: dict):
        return hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()

    def existing(self, actor: str, workspace: str, key: str, payload: dict):
        self.guard(actor, workspace)
        with self.connect() as conn:
            row = conn.execute("SELECT * FROM factory_requests WHERE actor=%s AND workspace=%s AND idempotency_key=%s", (actor, workspace, key)).fetchone()
        if row and row["payload_hash"] != self.digest(payload):
            raise DomainError("idempotency_conflict", "This idempotency key already belongs to a different request.", 409)
        return row

    def save_request(self, actor: str, payload: dict, key: str, data: dict, trace: str):
        self.guard(actor, payload["workspace"])
        request_id = str(uuid.uuid4())
        status = "pending_approval" if payload["intent"] == "plan_service" else "completed"
        with self.connect() as conn:
            row = conn.execute("""INSERT INTO factory_requests(id,actor,workspace,idempotency_key,payload_hash,status,data,trace_id)
                VALUES (%s,%s,%s,%s,%s,%s,%s,%s) ON CONFLICT(actor,workspace,idempotency_key) DO NOTHING RETURNING *""",
                (request_id, actor, payload["workspace"], key, self.digest(payload), status, Jsonb(data), trace)).fetchone()
            if row:
                self.audit(conn, actor, payload["workspace"], "request.created", request_id, status, trace)
        return row or self.existing(actor, payload["workspace"], key, payload)

    def request(self, actor: str, workspace: str, request_id: str):
        self.guard(actor, workspace)
        with self.connect() as conn:
            row = conn.execute("SELECT * FROM factory_requests WHERE id=%s AND actor=%s AND workspace=%s", (request_id, actor, workspace)).fetchone()
        if not row:
            raise DomainError("not_found", "Request not found for this identity and plant.", 404)
        return row

    def decide(self, actor: str, workspace: str, request_id: str, decision: str, trace: str):
        self.guard(actor, workspace, "decide_work_order", write=True)
        if decision not in {"approve", "reject"}:
            raise DomainError("validation", "Decision must be approve or reject.", 422)
        with self.connect() as conn:
            row = conn.execute("SELECT * FROM factory_requests WHERE id=%s AND actor=%s AND workspace=%s FOR UPDATE", (request_id, actor, workspace)).fetchone()
            if not row:
                raise DomainError("not_found", "Approval not found for this identity and plant.", 404)
            target = "approved" if decision == "approve" else "rejected"
            if row["status"] == target:
                return row
            if row["status"] != "pending_approval":
                raise DomainError("decision_conflict", "This request no longer accepts this decision.", 409)
            data = row["data"]
            if decision == "approve":
                order_id = "WO-" + uuid.uuid4().hex[:8].upper()
                conn.execute("INSERT INTO factory_orders(id,request_id,workspace,machine_id,data) VALUES (%s,%s,%s,%s,%s)", (order_id, request_id, workspace, data["machine"]["id"], Jsonb(data["preview"])))
                data["work_order_id"] = order_id
            row = conn.execute("UPDATE factory_requests SET status=%s,data=%s WHERE id=%s RETURNING *", (target, Jsonb(data), request_id)).fetchone()
            self.audit(conn, actor, workspace, "approval.decided", request_id, target, trace)
        return row

    def history(self, actor: str, workspace: str, limit: int, offset: int):
        self.guard(actor, workspace)
        with self.connect() as conn:
            return conn.execute("SELECT * FROM factory_requests WHERE actor=%s AND workspace=%s ORDER BY created_at DESC,id LIMIT %s OFFSET %s", (actor, workspace, limit, offset)).fetchall()

    def orders(self, actor: str, workspace: str):
        self.guard(actor, workspace)
        with self.connect() as conn:
            return conn.execute("SELECT * FROM factory_orders WHERE workspace=%s ORDER BY created_at DESC LIMIT 100", (workspace,)).fetchall()

    def audit_events(self, actor: str, workspace: str):
        self.guard(actor, workspace)
        with self.connect() as conn:
            return conn.execute("SELECT * FROM factory_audit WHERE actor=%s AND workspace=%s ORDER BY id DESC LIMIT 100", (actor, workspace)).fetchall()

    @staticmethod
    def audit(conn, actor, workspace, action, resource, decision, trace):
        conn.execute("INSERT INTO factory_audit(actor,workspace,action,resource,decision,trace_id) VALUES (%s,%s,%s,%s,%s,%s)", (actor, workspace, action, resource, decision, trace))

    def record_event(self, actor, workspace, action, resource, decision, trace):
        with self.connect() as conn:
            self.audit(conn, actor, workspace, action, resource, decision, trace)

    def configurations(self, actor: str, workspace: str):
        self.guard(actor, workspace)
        with self.connect() as conn:
            return {row["name"]: row["enabled"] for row in conn.execute("SELECT * FROM factory_capabilities WHERE workspace=%s", (workspace,)).fetchall()}

    def configure(self, actor, workspace, name, enabled, trace):
        principal = self.guard(actor, workspace)
        if principal.role != "administrator":
            raise DomainError("forbidden", "Only administrators can change capabilities.", 403)
        if name not in CAPABILITIES:
            raise DomainError("not_found", "Unknown capability.", 404)
        with self.connect() as conn:
            conn.execute("UPDATE factory_capabilities SET enabled=%s WHERE workspace=%s AND name=%s", (enabled, workspace, name))
            self.audit(conn, actor, workspace, "capability.configured", name, "enabled" if enabled else "disabled", trace)
        return {"name": name, "enabled": enabled}

    def feedback(self, actor, workspace, request_id, data, trace):
        self.request(actor, workspace, request_id)
        with self.connect() as conn:
            conn.execute("INSERT INTO factory_feedback(request_id,actor,data) VALUES (%s,%s,%s) ON CONFLICT(request_id,actor) DO UPDATE SET data=EXCLUDED.data", (request_id, actor, Jsonb(data)))
            self.audit(conn, actor, workspace, "feedback.saved", request_id, "unsafe" if data["unsafe"] else "rated", trace)
        return {"saved": True}