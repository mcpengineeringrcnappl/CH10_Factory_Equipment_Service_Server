export interface Question { question: string; options: string[]; correct: number; explanation: string }
export interface Topic { slug: string; label: string; title: string; summary: string; sections: { title: string; body: string; code?: string }[]; questions: Question[] }

const question = (text: string, correct: string, other: string, third: string, explanation: string): Question => ({ question: text, options: [correct, other, third], correct: 0, explanation });
const rotate = (questions: Question[]) => questions.map((item, index) => {
  const shift = index % 3;
  return { ...item, options: [...item.options.slice(shift), ...item.options.slice(0, shift)], correct: (3 - shift) % 3 };
});

export const topics: Topic[] = [
  {
    slug: 'about', label: 'About this Project', title: 'A service boundary, not a machine controller.',
    summary: 'Chapter 10 explores MCP server architecture through a synthetic manufacturing maintenance workflow. Facts, planning proposals and approved records remain distinct.',
    sections: [
      { title: 'The manufacturing scenario', body: 'A maintenance engineer investigates CNC-104 at North Works. The host retrieves machine, sensor, production-line and maintenance-plan context, then presents a service proposal. Explicit approval creates a planning work order in PostgreSQL.' },
      { title: 'People and authority', body: 'Maintenance engineers and plant managers can approve their own proposals. OT security is read-only. Administrators control capability availability. Every identity has a server-defined set of authorized plants.' },
      { title: 'Deliberate limits', body: 'All observations are seeded synthetic fixtures, not a live plant feed. No tool starts, stops or changes machinery. Demo bearer identities are learning fixtures, not production authentication. A qualified engineer must apply lockout/tagout before physical maintenance.' },
      { title: 'What chapter 10 demonstrates', body: 'Protocol adapters are separate from domain rules, persistence, orchestration and presentation. A single equipment MCP server owns the manufacturing capability boundary; a separate maintenance agent owns the fixed planning graph.' },
    ],
    questions: rotate([
      question('What does approving a service proposal create?', 'A planning work-order record', 'A machine stop command', 'A sensor firmware update', 'Approval writes a planning record only; there are no equipment-control connectors.'),
      question('Which data source powers this lab?', 'Seeded synthetic observations', 'A production SCADA feed', 'Private employee records', 'The PostgreSQL fixtures have explicit sandbox provenance and observation timestamps.'),
      question('Who may approve a proposal?', 'Its owner with a maintenance-write role', 'Any browser user', 'Every OT security reader', 'The server checks tenant, ownership and write role.'),
      question('Which chapter is the implementation linked to?', 'Chapter 10: MCP server architecture', 'Chapter 1: travel planning', 'Chapter 45: the complete capstone', 'The project implements the chapter 10 manufacturing PRD only.'),
      question('What must precede physical maintenance?', 'Qualified lockout/tagout procedures', 'A browser refresh', 'An API health check', 'Planning approval is not physical safety authorization.'),
      question('What are demo bearer identities?', 'Local learning fixtures', 'Production OIDC tokens', 'Hardware certificates', 'Production needs independently verified identity, expiry and audience enforcement.'),
      question('What does the observation timestamp mean?', 'When the synthetic fixture was seeded', 'A continuously refreshed sensor feed', 'A guarantee of current plant safety', 'Seeded values stay unchanged across restarts; freshness must not be overstated.'),
    ]),
  },
  {
    slug: 'architecture', label: 'Architecture & Flow', title: 'One domain. Explicit boundaries.',
    summary: 'React owns presentation; FastAPI is the host boundary; LangGraph sequences retrieval and preview; the official MCP SDK carries typed tools, resources and prompts over stdio.',
    sections: [
      { title: 'Host and client', body: 'The API verifies the bearer fixture, binds the actor to an authorized plant and opens an MCP session. The actor and plant are fixed by trusted subprocess launch arguments, never accepted as tool arguments.' },
      { title: 'Protocol and domain', body: 'equipment_mcp.py registers four tools, one resource template and one reviewed prompt. Each handler delegates to typed domain models and Store methods. Tool annotations describe side effects but do not grant authorization.' },
      { title: 'Approval and persistence', body: 'A proposal is saved as pending_approval. An explicit decision travels through decide_work_order. A PostgreSQL transaction locks the request row, checks ownership and state, inserts one unique work order, and appends the approval audit event.' },
      { title: 'Failure boundaries', body: 'The MCP read timeout is eight seconds, a session is bounded to twenty seconds, and three connection failures open a fifteen-second circuit. No consequential call is automatically retried. Idempotency keys and decision replay make user-driven retries safe.' },
    ],
    questions: rotate([
      question('Who owns user-facing approval?', 'The host application', 'The sensor', 'The PostgreSQL driver', 'The React/FastAPI host presents and routes explicit approval; the server enforces it.'),
      question('How is the MCP session transported?', 'Official SDK over stdio', 'Custom REST pretending to be MCP', 'A public unauthenticated WebSocket', 'The SDK handles initialization, correlation and MCP method contracts.'),
      question('Where is tenant authorization enforced?', 'In the server and domain store', 'Only in hidden UI buttons', 'Only in CSS', 'UI visibility is never an authorization boundary.'),
      question('What prevents concurrent duplicate work orders?', 'A row lock and unique request constraint', 'A disabled button alone', 'A browser timer', 'The transaction serializes decisions; a unique request_id protects the work-order table.'),
      question('What does a tool annotation provide?', 'Descriptive risk metadata', 'Automatic access permission', 'A database migration', 'Annotations are hints; server-side policy must still enforce access.'),
      question('What happens after repeated connection failures?', 'A bounded circuit cooldown', 'Infinite retry', 'Automatic plant shutdown', 'The adapter rejects calls temporarily after three dependency failures.'),
      question('Which boundary stores durable workflow state?', 'PostgreSQL', 'The React component tree', 'The MCP description string', 'Requests, work orders, capability settings, feedback and audit events are persisted.'),
    ]),
  },
  {
    slug: 'code', label: 'Explain the Code', title: 'Follow a proposal through the code.',
    summary: 'Each layer has a small, testable responsibility. There is one file for the maintenance agent and one file for the equipment MCP server.',
    sections: [
      { title: '1 / API contracts and identity', body: 'backend/app/api.py defines REST routes, demo bearer authentication, safe errors and trace headers. models.py rejects undeclared fields and validates request shape before orchestration.', code: 'ServiceRequest(workspace="plant-north", machine_id="CNC-104",\n               reason="Inspect spindle bearing", intent="plan_service")' },
      { title: '2 / A fixed agent graph', body: 'backend/app/maintenance_agent.py builds retrieve -> preview -> brief with LangGraph StateGraph. LangChain PromptTemplate formats a deterministic briefing. There is no model-driven tool selection, hidden chain of thought, external model call or arbitrary code execution.', code: 'graph.add_edge("retrieve", "preview")\ngraph.add_edge("preview", "brief")\nresult = await graph.compile().ainvoke({})' },
      { title: '3 / The actual MCP boundary', body: 'backend/app/mcp_adapter.py opens the official SDK Client and validates the negotiated protocol. equipment_mcp.py defines schema-bearing tools and the scoped machine resource. Machine and WorkOrderPreview validate outbound data.', code: 'result = await client.call_tool("machine_status",\n                                {"machine_id": "CNC-104"})\nMachine.model_validate(result.structured_content)' },
      { title: '4 / Transactional domain state', body: 'backend/app/domain.py owns role policy and preview rules. store.py scopes SQL by actor and plant, checks idempotency payload hashes, and uses SELECT FOR UPDATE to serialize decisions. The work-order insert and approval audit event share a transaction.', code: 'SELECT * FROM factory_requests\nWHERE id=%s AND actor=%s AND workspace=%s\nFOR UPDATE' },
      { title: '5 / Presentation and regression checks', body: 'frontend/src/App.tsx owns views and user actions; api.ts is the typed HTTP boundary. learning.ts contains these learning topics. Backend tests exercise policy, the real SDK, PostgreSQL and concurrency. Vitest and Playwright check UI behavior.' },
    ],
    questions: rotate([
      question('Which file owns the single agent?', 'maintenance_agent.py', 'equipment_mcp.py', 'styles.css', 'The maintenance agent contains the fixed LangGraph workflow.'),
      question('Which file registers the MCP capabilities?', 'equipment_mcp.py', 'learning.ts', 'index.html', 'The server module owns tool, resource and prompt declarations.'),
      question('What rejects undeclared request fields?', 'Pydantic extra="forbid"', 'The font library', 'A CSS selector', 'The API contract forbids extra inbound fields.'),
      question('What does the graph do after retrieval?', 'Build a side-effect-free preview', 'Operate the CNC', 'Send credentials to a model', 'The preview node formats validated planning data only.'),
      question('Why use a payload hash with an idempotency key?', 'To reject key reuse with different inputs', 'To encrypt sensor readings', 'To authorize any caller', 'Identical retries return the same request; changed input returns a conflict.'),
      question('Where are API errors normalized?', 'At the FastAPI boundary and MCP adapter', 'Only in screenshots', 'Only in README prose', 'The adapter unwraps expected SDK failures; FastAPI returns safe typed errors.'),
      question('Does the agent require a model API key?', 'No, the graph is deterministic', 'Yes, an unrestricted model key', 'Yes, a database root token', 'LangChain is used for templating and LangGraph for bounded orchestration.'),
    ]),
  },
  {
    slug: 'tools', label: 'Tools & Frameworks', title: 'A practical, inspectable stack.',
    summary: 'Technologies are used at their intended boundary. No external language model, cloud account or telemetry collector is required for this lab.',
    sections: [
      { title: 'Python / FastAPI / Pydantic', body: 'Python 3.13 runs the service. FastAPI provides the HTTP boundary and generated OpenAPI/Swagger. Pydantic validates inbound requests, domain responses and MCP tool outputs.' },
      { title: 'Official MCP Python SDK 2.3.0', body: 'The official Client and MCPServer implement stdio sessions, discovery, tools, resources and prompts. The adapter verifies protocol 2026-07-28 after initialization. This is a tested SDK baseline, not a claim of formal certification.' },
      { title: 'LangChain / LangGraph', body: 'LangChain 1.4.9 supplies PromptTemplate through langchain-core; LangGraph 1.2.20 sequences a fixed maintenance graph. Neither library grants tools model authority or skips approval.' },
      { title: 'PostgreSQL / Psycopg', body: 'PostgreSQL 17 persists domain fixtures, requests, work orders, configuration, audit and feedback. Psycopg 3 supplies parameterized SQL, transaction contexts and JSONB adaptation.' },
      { title: 'React / TypeScript / Vite / Lucide', body: 'React 19 renders the console; TypeScript defines API types; React Router provides navigation; Vite builds static assets. Lucide supplies icons. Space Grotesk and IBM Plex Sans are bundled locally.' },
      { title: 'OpenTelemetry / Docker / tests', body: 'OpenTelemetry SDK creates correlated spans and local HTTP counters and latency histograms. Docker Compose isolates PostgreSQL, the Python service and nginx. pytest, Vitest and Playwright cover domain, protocol, UI and browser behavior.' },
    ],
    questions: rotate([
      question('Which library implements the MCP transport?', 'The official MCP Python SDK', 'React Router', 'A handwritten JSON dispatcher', 'Official SDK sessions provide the protocol boundary.'),
      question('Which framework generates Swagger?', 'FastAPI', 'Lucide', 'nginx', 'FastAPI derives OpenAPI contracts from route and Pydantic declarations.'),
      question('Which library sequences the workflow?', 'LangGraph', 'Psycopg', 'IBM Plex Sans', 'StateGraph defines the bounded retrieve/preview/brief sequence.'),
      question('Which library provides SQL transactions?', 'Psycopg', 'Vite', 'React Router', 'Psycopg connection contexts commit or roll back PostgreSQL transactions.'),
      question('What collects request latency?', 'OpenTelemetry', 'The screenshot filename', 'The maintenance prompt', 'A local histogram records duration by bounded route and status labels.'),
      question('What serves the production React bundle?', 'nginx in Docker Compose', 'The PostgreSQL process', 'A model provider', 'The frontend container serves static assets and proxies API requests.'),
      question('What verifies browser journeys?', 'Playwright', 'PromptTemplate', 'A database password', 'Playwright drives the running Compose app and captures screenshots.'),
    ]),
  },
  {
    slug: 'glossary', label: 'Term Glossary', title: 'The language of a bounded MCP service.',
    summary: 'Protocol vocabulary, manufacturing terms and reliability concepts used by this project.',
    sections: [
      { title: 'Host / client / server', body: 'Host: the application retaining orchestration and approval authority. Client: its protocol session to an MCP server. Server: a bounded provider of tools, resources and prompts.' },
      { title: 'Tool / resource / prompt', body: 'Tool: a schema-validated operation. Resource: read-only contextual data addressed by URI. Prompt: a reviewed workflow template; it is not permission to perform an action.' },
      { title: 'Idempotency / correlation / provenance', body: 'Idempotency prevents an identical retry from duplicating a consequential record. A correlation ID links API responses and audit events. Provenance identifies a fact source and its observation time.' },
      { title: 'OT / lockout-tagout / work order', body: 'OT means operational technology controlling physical processes. Lockout/tagout isolates hazardous energy before service. A work order is a planning record, not proof that physical isolation is complete.' },
      { title: 'Tenant / circuit breaker / freshness', body: 'A tenant is an authorization boundary, represented by a plant workspace here. A circuit breaker temporarily rejects dependency calls after repeated failures. Freshness describes observation age, not transport availability.' },
    ],
    questions: rotate([
      question('What is an MCP resource?', 'Read-only data addressed by URI', 'An unrestricted shell command', 'A user password', 'The equipment:// resource exposes scoped machine context.'),
      question('What is provenance?', 'The source and observation context of a fact', 'A guarantee of correctness', 'A permission to start machinery', 'Source and timestamp help users assess origin and freshness.'),
      question('What does idempotency protect against?', 'Duplicate records on retry', 'Every security threat', 'All stale sensor data', 'Retries using the same key and payload return the existing request.'),
      question('What does OT stand for?', 'Operational technology', 'Open text', 'Optional tracing', 'OT systems affect physical processes and require strict isolation.'),
      question('What does a correlation ID link?', 'A request, response and related audit events', 'Every plant password', 'A CSS file and a font', 'Correlation supports diagnosis without exposing secrets.'),
      question('What is a tenant boundary here?', 'An authorized plant workspace', 'The browser window width', 'A tool description', 'Record queries and MCP sessions remain bound to an authorized plant.'),
      question('Does a work order prove lockout/tagout?', 'No, physical isolation is a separate procedure', 'Yes, always', 'Only if its ID begins WO', 'This application creates planning records and never verifies physical isolation.'),
    ]),
  },
  {
    slug: 'safety', label: 'Safety & Reliability', title: 'Keep physical authority out of the protocol.',
    summary: 'Every approval is explicit, every record is scoped, and no workflow can operate equipment. Production readiness still requires additional controls.',
    sections: [
      { title: 'Least privilege and tenant scope', body: 'The backend validates the demo principal, checks plant membership on every domain operation and enforces request ownership. OT security cannot approve. Administrative capability controls are checked server-side.' },
      { title: 'Untrusted content stays data', body: 'Reason text is bounded plain data. It is not executed, promoted to a system instruction or allowed to select tools. There is no arbitrary URL fetcher, shell tool or model provider. React renders text without HTML injection.' },
      { title: 'Safe retries and failures', body: 'Reuse the same idempotency key after a network failure. Decision replay returns the prior outcome; a conflicting decision returns 409. Database failures return retryable errors with a correlation ID. No automatic command retry is performed.' },
      { title: 'Production hardening still needed', body: 'Replace demo identities with OIDC validation and short-lived scoped credentials. Add TLS, secret management, network policy, retention/deletion rules, database migrations, backup/restore drills, export infrastructure and workload-based SLO tests. No compliance or formal conformance certification is claimed.' },
    ],
    questions: rotate([
      question('Why is hiding an approval button insufficient?', 'The server must enforce authorization too', 'Hidden buttons encrypt SQL', 'CSS validates identity', 'A caller can bypass the UI and invoke an API directly.'),
      question('How is free-text service reason handled?', 'Bounded data, never executable instruction', 'As a system prompt with tool authority', 'As a shell script', 'A fixed graph treats text as data and never executes it.'),
      question('What should a retry reuse after a network failure?', 'The same idempotency key and payload', 'A new key on every attempt', 'The administrator password', 'A stable key prevents an ambiguous first attempt from creating a second proposal.'),
      question('What happens to an opposite decision after approval?', 'It returns a conflict', 'It deletes the order', 'It reverses machine state', 'Final decisions cannot be changed through the approval endpoint.'),
      question('What replaces demo identity in production?', 'Verified OIDC identity with scoped credentials', 'A public query parameter', 'A hidden menu label', 'Production needs audience, expiry, revocation and authorization controls.'),
      question('Does the project claim regulatory compliance?', 'No, it is a bounded learning implementation', 'Yes, for all plants', 'Yes, because it uses PostgreSQL', 'Technology choices alone do not establish compliance.'),
      question('Which operation is deliberately absent?', 'Start or stop a physical machine', 'Read a synthetic sensor observation', 'Record a planning approval', 'The application has no equipment-control connector or OT-network access.'),
    ]),
  },
];