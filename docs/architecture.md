# Architecture and Operational Boundaries

## Components

```mermaid
flowchart LR
    UI[React host] --> API[FastAPI identity and contracts]
    API --> GRAPH[LangGraph maintenance agent]
    GRAPH --> CLIENT[Official MCP client adapter]
    API --> CLIENT
    CLIENT -->|Initialized stdio session| MCP[Equipment MCP server]
    MCP --> DOMAIN[Domain policy and planning rules]
    DOMAIN --> DB[(PostgreSQL)]
    API --> DB
    API --> OBS[OpenTelemetry and structured logs]
    CLIENT --> OBS
```

| Module | Responsibility |
|---|---|
| [api.py](../backend/app/api.py) | REST routes, trusted principal, validation errors and observability |
| [models.py](../backend/app/models.py) | Explicit inbound and machine/preview output contracts |
| [domain.py](../backend/app/domain.py) | Identity fixtures, tenant/role policy, synthetic fixtures and side-effect-free preview |
| [store.py](../backend/app/store.py) | Parameterized scoped SQL, idempotency, transactional decisions and audit |
| [mcp_adapter.py](../backend/app/mcp_adapter.py) | SDK lifecycle, discovery, timeouts, circuit breaker, typed failures and tool audit |
| [equipment_mcp.py](../backend/app/equipment_mcp.py) | The single domain MCP server and its tools, resource and prompt |
| [maintenance_agent.py](../backend/app/maintenance_agent.py) | The single fixed LangGraph agent and LangChain briefing template |
| [App.tsx](../frontend/src/App.tsx) | Operational views, plant/identity context, explicit confirmation and feedback |
| [api.ts](../frontend/src/api.ts) | Typed browser API and safe errors |
| [KnowledgeBase.tsx](../frontend/src/KnowledgeBase.tsx) | Learning articles, scored assessments and answer explanations |

The graph has three nodes: retrieve machine context, preview planning data (or skip for read-only inspection), and render a deterministic briefing. It has no model-driven routing or write node. A separate human action invokes the approval tool. One file owns the agent; one file owns the MCP server.

## MCP capabilities

The official `mcp==2.3.0` SDK implements transport framing, initialization and method contracts. The live client asserts protocol `2026-07-28` after negotiation. This is the tested baseline, not a claim that the lab implements every optional MCP feature or has formal certification.

| Surface | Name / URI | Side effect |
|---|---|---|
| Tool | `list_machines` | None |
| Tool | `machine_status` | None |
| Tool | `preview_work_order` | None |
| Tool | `decide_work_order` | Explicit decision; approval inserts one planning order |
| Resource template | `equipment://{workspace_id}/machines/{machine_id}` | Read-only scoped context |
| Prompt | `maintenance_brief`, v1.0 | Reviewed planning template only |

Read-only tools carry read-only/idempotency/closed-world annotations. The decision tool advertises a write side effect and idempotent replay. These hints never substitute for policy checks. Discovery compares the actual SDK registry with the approved catalogue and filters disabled capabilities. MCP annotations and schemas are visible in the React explorer. Resource and prompt retrieval also execute through the SDK; REST routes are the BFF, not an alternative implementation of the protocol.

References: [official Python SDK](https://github.com/modelcontextprotocol/python-sdk), [MCP specification](https://modelcontextprotocol.io/specification), [tools](https://modelcontextprotocol.io/specification/latest/server/tools), [resources](https://modelcontextprotocol.io/specification/latest/server/resources), [prompts](https://modelcontextprotocol.io/specification/latest/server/prompts). Optional subscriptions, remote Streamable HTTP/OAuth and external connectors are not claimed here.

## Consequential action sequence

```mermaid
sequenceDiagram
    actor Engineer
    participant UI as React host
    participant API as FastAPI
    participant MCP as Equipment MCP server
    participant DB as PostgreSQL
    Engineer->>UI: Request service preview
    UI->>API: POST request + stable idempotency key
    API->>MCP: Read status and preview through SDK
    MCP-->>API: Typed facts, source, observation, planning preview
    API->>DB: Save pending proposal + audit
    API-->>UI: Preview and correlation ID
    Engineer->>UI: Review, acknowledge and approve
    UI->>API: POST explicit decision
    API->>MCP: decide_work_order with trusted session context
    MCP->>DB: Lock owned request; check role/state
    MCP->>DB: Insert unique work order + final decision + audit atomically
    MCP-->>UI: Final result via API
```

There is no physical-equipment connector. A planning record does not verify lockout/tagout or authorize physical maintenance. Facts and source data are never promoted to instructions, and free text cannot choose a tool or URL.

## Persistence and data policy

PostgreSQL tables: `factory_machines`, `factory_capabilities`, `factory_requests`, `factory_orders`, `factory_audit`, `factory_feedback`. Production line, sensor and maintenance plan are explicit machine fields in synthetic fixtures. Identity fixtures are trusted application configuration rather than a production identity database. Server registration is fixed to the bundled server. Audit events record invocations and approval outcomes with trace references.

Machine observations are seeded once with sandbox source URIs and timestamps; restarts do not falsify freshness. Re-reading a fixture is not a new sensor observation. The topology shows an illustrative manufacturing-stage ordering, not physical coordinates or confirmed plant interconnections.

All application tables contain synthetic lab data only. Retention is indefinite for the local exercise; no automatic deletion runs. Feedback can be updated by its owner. Final approval decisions cannot be reversed through the API. Authorized GET routes support bounded inspection; SQL backup supports complete lab export. Database-volume deletion destroys the lab dataset and must be an explicit operator choice. Production retention, deletion, privacy review and tamper-resistant evidence storage remain release blockers.

## Failure and concurrency policy

- MCP per-read timeout: 8 seconds; total session budget: 20 seconds; normal context exit closes the subprocess/session.
- PostgreSQL connection timeout: 3 seconds; statement timeout: 5 seconds; lock timeout: 3 seconds.
- Circuit: 3 dependency connection failures open a 15-second cooldown; the next eligible session probes recovery.
- Browser operation timeout: 25 seconds; unmount cancels read requests.
- Retry policy: no hidden automatic command retries. Users can repeat the same request key/payload or same final decision safely.
- Duplicate request keys are unique per actor/plant and bound to a payload digest. Decisions lock the request row, and each work order has a unique request reference.
- SQL uses parameters. Every domain retrieval checks plant access; request retrieval and approval also check ownership.
- Errors return safe categories and trace IDs. SDK error wrappers are normalized at the adapter, not exposed as task-group traces.

## Operational Runbook

Use the [README Compose instructions](../README.md#run-with-docker-compose). API and UI bind to loopback; PostgreSQL has no published port. The backend runs as a non-root user on a read-only filesystem with temporary scratch space. An explicit private subnet avoids exhausted Docker default pools.

```bash
docker compose ps
docker compose logs --tail=100 backend
docker compose exec -T postgres pg_isready -U factory -d factory
docker compose exec -T backend python -m pytest -q -p no:cacheprovider -o asyncio_default_fixture_loop_scope=function
docker compose exec -T postgres pg_dump -U factory -d factory > factory-lab-backup.sql
```

Backups contain the entire synthetic lab and should still be handled as operator artifacts. Restore into a separate disposable database and verify row counts and approvals before planning production recovery; restoration drills have not been qualified here. `docker compose stop` preserves the volume. Do not remove the data volume unless the synthetic dataset can be discarded.

Readiness verifies PostgreSQL; MCP is an on-demand child session tested through discovery or a workflow request. OpenTelemetry generates spans/correlation and local HTTP aggregates, but no external exporter or durable trace store is configured. Logs do not include bearer tokens, connection strings or request bodies.

Before production: verified OIDC with audience/expiry/revocation, TLS, managed secrets and rotation, network and OT isolation, least-privilege database roles, migration tooling, retention/deletion jobs, backup/restore drills, alerting/export, audit integrity, dependency scanning, concurrency/load/cancellation/recovery tests and workload-specific SLOs. Initial lab targets to validate are API read p95 below 3 seconds, workflow-preview p95 below 5 seconds, and zero duplicate orders under concurrent decision replay; these are targets, not measured SLO claims. Human safety procedures are always separate.