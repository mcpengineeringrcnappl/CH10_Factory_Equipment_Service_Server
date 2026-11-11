# Factory Equipment Service Server

Chapter 10 of MCP Engineering: a runnable manufacturing maintenance lab implementing the [Factory Equipment Service PRD](../../MCP_Chapterwise_Project_PRDs_Python_React_v1/PRDs/CH10_Factory_Equipment_Service_Server.md). Python/FastAPI, React/TypeScript, PostgreSQL, the official MCP SDK, LangChain and LangGraph are connected end to end.

> Synthetic observations only. Approval creates a planning work order, never a machine-control command. Demo identities are public learning fixtures, not production authentication.

## Run with Docker Compose

Prerequisites: Docker Desktop/Engine with Compose v2; Python 3 for the one-time private credential generation. Run from this project directory:

```bash
python3 -c 'import os,secrets; fd=os.open(".env", os.O_WRONLY|os.O_CREAT|os.O_EXCL, 0o600); f=os.fdopen(fd,"w"); f.write("POSTGRES_PASSWORD="+secrets.token_hex(32)+"\n"); f.close()'
docker compose up --build -d --wait
docker compose ps
```

The credential command refuses to overwrite an existing ignored `.env`. Keep it for subsequent starts. The PostgreSQL database persists in the `factory-data` volume and is not published to the host. Published services bind to loopback. Optional settings are documented in [.env.example](.env.example); change `UI_PORT`, `API_PORT` or `FACTORY_SUBNET` if they conflict with local services. This project uses an explicit private subnet because some multi-project Docker hosts exhaust their default address pools.

| Surface | URL |
|---|---|
| Equipment console | <http://127.0.0.1:5183> |
| Maintenance planning | <http://127.0.0.1:5183/workflow?machine=CNC-104> |
| API Explorer | <http://127.0.0.1:5183/api> |
| Swagger UI | <http://127.0.0.1:5183/docs> |
| Raw OpenAPI contract | <http://127.0.0.1:5183/openapi.json> |
| Backend readiness | <http://127.0.0.1:8010/api/v1/health> |

```bash
docker compose logs --tail=80 backend
docker compose stop       # preserve credentials and database
docker compose up -d      # resume
```

## Complete a maintenance journey

1. Use the default maintenance-engineer identity and North Works workspace.
2. Inspect CNC-104's synthetic vibration, temperature, sensor, line and maintenance-plan context.
3. Open Maintenance workflow and preview a service proposal. The request travels through a real MCP stdio session and a fixed LangGraph workflow; preview creates no work order.
4. Review the proposal, source, observation time, limitations and correlation ID.
5. Choose Review approval, acknowledge the planning boundary and explicitly approve. PostgreSQL atomically creates one work order and its approval audit event.
6. Inspect History & audit, rate the result or flag it as unsafe, and compare the read-only OT security role.
7. Select Administrator to enable/disable registered capabilities. Server-side policy rejects disabled capabilities even when an API caller bypasses the UI.

## Implemented stack

| Technology | Actual use |
|---|---|
| Python 3.13, FastAPI, Pydantic | API boundary, identity context, validation and generated Swagger/OpenAPI |
| Official MCP Python SDK 2.3.0 | Initialized stdio client/server sessions, discovery, four tools, resource template and prompt |
| LangChain 1.4.9 / langchain-core | Deterministic maintenance briefing with `PromptTemplate` |
| LangGraph 1.2.20 | Fixed retrieve -> preview -> brief workflow, with no autonomous write node |
| PostgreSQL 17 / Psycopg 3 | Scoped equipment, requests, work orders, capability settings, feedback and audit |
| OpenTelemetry SDK | Request/MCP spans, trace correlation, local HTTP counters and latency histograms |
| React 19, TypeScript, Router, Vite | Responsive operational console, typed client and client-side routes |
| Lucide, bundled fonts, functional SVG | Icon controls, production-flow and architecture infographics, reduced-motion-aware animation |
| pytest, Vitest, Playwright, axe | Domain, database, MCP protocol, UI, browser and automated accessibility checks |
| Docker Compose / nginx | Isolated three-service deployment and same-origin API proxy |

The tested dependency set is in [backend/requirements.lock](backend/requirements.lock) and [frontend/package-lock.json](frontend/package-lock.json). [backend/requirements.txt](backend/requirements.txt) lists the direct Python requirements. No external model, LangSmith tracing or cloud telemetry exporter is enabled. The negotiated MCP protocol baseline is `2026-07-28`; it is checked by the live adapter and tests, not inferred from REST routes.

## Knowledge Base

Dedicated left-menu topics: About this Project, Architecture & Flow, Explain the Code, Tools & Frameworks, Term Glossary, and Safety & Reliability. Each has seven scored questions with answer explanations, for **42 questions** total. Check My Understanding stays at the bottom of the main left navigation. Code explanations name the actual modules; agent and MCP-server logic each have their own file.

## API and architecture

All **17 REST operations** are documented by the live API Explorer and Swagger. The [API reference](docs/API.md) explains identity fixtures, contracts, idempotency and error categories. The [architecture notes](docs/architecture.md) cover trust boundaries, MCP surfaces, persistence and operational limits. The [verification matrix](docs/verification.md) distinguishes verified behavior from production-hardening work.

## Tests and screenshots

```bash
docker compose exec -T backend python -m pytest -q -p no:cacheprovider -o asyncio_default_fixture_loop_scope=function
cd frontend
npm ci
npm test
npm run build
npx playwright install chromium   # one-time, if Chromium is absent
npm run test:e2e
npm run screenshots
```

Browser tests and captures target the running Compose app. Set `BASE_URL` when changing `UI_PORT`. Integration tests create synthetic requests and planning orders in the lab database; they do not erase existing records. No load or recovery qualification is implied by these functional checks.

Verified: **18 backend tests, 11 frontend tests, 20 browser tests**, including five automated WCAG A/AA scans. Automated scans do not establish full accessibility certification.

## Working screenshots

![Working equipment console](docs/screenshots/01-equipment-overview.png)

- [Service preview](docs/screenshots/02-service-preview.png)
- [Explicit approval dialog](docs/screenshots/03-approval-dialog.png)
- [Approved planning work order](docs/screenshots/04-approved-work-order.png)
- [MCP capabilities](docs/screenshots/05-mcp-capabilities.png)
- [Explain the Code](docs/screenshots/07-explain-the-code.png)
- [Term Glossary](docs/screenshots/08-term-glossary.png)
- [Tools & Frameworks](docs/screenshots/09-tools-frameworks.png)
- [Swagger UI](docs/screenshots/12-swagger.png)
- [Mobile console](docs/screenshots/15-equipment-mobile.png)

The [screenshot index](docs/screenshots/index.md) links all 16 working captures and their reproduction command.

## Scope and limits

This delivery implements **chapter 10 only**. Existing chapters 1-9 have separate folders; **chapters 11-45 remain pending**. No earlier chapter was requalified by this work. Fixtures are immutable observations seeded once, not a live sensor feed. The logical production diagram is illustrative, not a plant-floor survey.

This is a local learning deployment. Production still requires verified OIDC identity, TLS, OT network policy, secret rotation, migrations, retention/deletion controls, backup/restore drills, telemetry export, concurrency/load tests and measurable SLOs. There is no physical-equipment connector, subscription feed, formal MCP certification or compliance claim. See [production limits and runbook](docs/architecture.md#operational-runbook).