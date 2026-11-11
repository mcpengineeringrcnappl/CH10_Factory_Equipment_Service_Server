# API Reference

The executable source of truth is [Swagger UI](http://127.0.0.1:5183/docs) and its [OpenAPI document](http://127.0.0.1:5183/openapi.json). The [in-app API Explorer](http://127.0.0.1:5183/api) renders every operation, parameters, request schemas, response contracts and shared Pydantic schemas directly from that document. It can execute GET operations; consequential actions stay in the governed workflow. Swagger can invoke commands after authorization.

## Identity and scoping

Except for liveness, readiness and documentation, operations require `Authorization: Bearer <demo-identity>`. These known tokens are intentionally public fixtures; do not expose this deployment to an untrusted network.

| Fixture | Role | Plants | Maintenance approval |
|---|---|---|---|
| `demo-engineer` | maintenance_engineer | North | Own proposals |
| `demo-manager` | plant_manager | North, South | Own proposals |
| `demo-security` | ot_security | North | Never |
| `demo-admin` | administrator | North, South | Own proposals; capability configuration |

Workspace IDs are `plant-north` and `plant-south`. Requests, feedback and audit retrieval are actor-scoped as well as plant-scoped. Equipment and approved planning orders are shared within an authorized plant. API tokens are not stored in browser storage. Tools do not accept caller-supplied actor or tenant arguments: the MCP session is launched with trusted server-side identity context.

## Operations

| Method | Path | Purpose |
|---|---|---|
| GET | `/health/live` | Process liveness; public |
| GET | `/api/v1/health` | PostgreSQL readiness and configured MCP baseline; public |
| GET | `/api/v1/workspaces` | Authorized plants and current role |
| GET | `/api/v1/machines` | Scoped inventory through live MCP |
| GET | `/api/v1/machines/{machine_id}/resource` | Read a scoped MCP machine resource |
| GET | `/api/v1/machines/{machine_id}/prompt` | Read the reviewed maintenance prompt, version 1.0 |
| GET | `/api/v1/capabilities` | Live approved tools, resource templates and prompts with schemas |
| POST | `/api/v1/requests` | Inspect context or create a pending planning proposal |
| GET | `/api/v1/requests/{request_id}` | Retrieve an owned request |
| POST | `/api/v1/approvals/{approval_id}/decision` | Explicitly approve or reject an owned pending proposal |
| GET | `/api/v1/history` | Owned request history; `limit` 1-50, `offset` 0-10000 |
| GET | `/api/v1/work-orders` | Most recent 100 planning orders in the authorized plant |
| GET | `/api/v1/audit` | Most recent 100 audit events for this actor and plant |
| POST | `/api/v1/requests/{request_id}/feedback` | Rate usefulness and flag incorrect/unsafe output |
| GET | `/api/v1/admin/capabilities` | Enabled/disabled configuration; administrator only |
| PATCH | `/api/v1/admin/capabilities/{name}` | Change availability within one plant; administrator only |
| GET | `/api/v1/metrics` | Local OpenTelemetry aggregates; administrator only |

All plant-specific GET routes use the `workspace` query parameter. Request, approval and capability-update commands carry `workspace` in their JSON body; feedback uses the query parameter. Pydantic rejects extra body fields. Documentation endpoints are additional framework-provided surfaces, not counted among the 17 application operations.

## Create and decide

```bash
curl -sS http://127.0.0.1:8010/api/v1/requests \
  -H 'Authorization: Bearer demo-engineer' \
  -H 'Content-Type: application/json' \
  -H 'Idempotency-Key: example-cnc-service-001' \
  -d '{"workspace":"plant-north","machine_id":"CNC-104","reason":"Inspect the elevated spindle vibration","intent":"plan_service"}'
```

`intent` is `plan_service` or `inspect`. The reason must contain 10-500 characters; the machine ID must match the declared identifier pattern. Responses contain `id`, `status`, `actor`, `workspace`, `created_at`, `trace_id` and `data`. Structured data includes the machine, a side-effect-free preview when requested, source/observation metadata, deterministic summary, workflow/version and negotiated protocol baseline.

Save the returned `id`. After reviewing the exact proposal, decide explicitly:

```bash
curl -sS http://127.0.0.1:8010/api/v1/approvals/REQUEST_ID/decision \
  -H 'Authorization: Bearer demo-engineer' \
  -H 'Content-Type: application/json' \
  -d '{"workspace":"plant-north","decision":"approve"}'
```

`decision` accepts `approve` or `reject`. Approving creates one unique planning work order; rejecting creates none. The response includes the final status and, on approval, `data.work_order_id`. A completed read-only inspection has no approval transition. Only the owner with a maintenance-write role may decide.

`Idempotency-Key` is required on request creation, with 8-128 characters. Reusing the same actor/plant/key and identical normalized payload returns the original request. A changed payload returns 409. Concurrent duplicate decisions serialize under a row lock; same-decision replay returns the prior result, while an opposite final decision returns 409. The browser retains the original request key after an ambiguous failure. There are no automatic command retries.

## Feedback and administration

Feedback body: `{"rating":4,"reason":"Useful source context","unsafe":false}`. Rating is 1-5, reason is 3-500 characters. Repeating feedback updates that actor's existing feedback for the owned request.

Capability-update body: `{"workspace":"plant-north","enabled":false}`. The administrator can change only existing, registered capabilities, not register arbitrary commands or server URLs. Disabled capabilities disappear from discovery and are denied on direct invocation as well. The server registration is fixed to the bundled equipment server.

## Errors and observability

```json
{
  "error": {
    "category": "capability_disabled",
    "message": "This plant capability is disabled by an administrator.",
    "retryable": false,
    "correlation_id": "32-character-trace-identifier"
  }
}
```

| Category | HTTP | Recovery |
|---|---|---|
| unauthenticated | 401 | Select a valid demo identity |
| forbidden | 403 | Use an authorized identity/plant; do not retry unchanged |
| not_found | 404 | Verify a permitted record ID |
| capability_disabled | 409 | Ask the administrator to review availability |
| idempotency_conflict | 409 | Preserve the original payload, or intentionally create a new command key |
| decision_conflict | 409 | Inspect the already-final decision |
| validation | 422 | Correct the documented fields |
| protocol_mismatch / provider_contract | 502 | Inspect the pinned server/SDK contract |
| dependency_unavailable | 503 | Retry safely after recovery/circuit cooldown |
| internal | 500 | Investigate with the correlation ID |

Responses use `Cache-Control: no-store`; correlation IDs are returned in `X-Correlation-ID` and safe error bodies. Structured HTTP logs omit bearer credentials and request bodies. Audit records capture actor, plant, action, resource, decision, time and correlation ID. Local OpenTelemetry metrics aggregate bounded route/method/status labels; no external span exporter is configured. Readiness checks PostgreSQL, not an always-open MCP connection; live capability discovery verifies the actual on-demand session.