# Working Project Screenshots

Captured with Chromium against the running three-service Docker Compose application, not mockups. Desktop viewport: 1440 x 1050; mobile: 390 x 844. Full-page captures can be taller than the viewport. All machine data is synthetic.

| Capture | Working view |
|---|---|
| [01 Equipment overview](01-equipment-overview.png) | Fleet metrics, production diagram, equipment filters and table |
| [02 Service preview](02-service-preview.png) | Typed machine context, safety boundary and pending planning proposal |
| [03 Approval dialog](03-approval-dialog.png) | Explicit human acknowledgement before a work-order write |
| [04 Approved work order](04-approved-work-order.png) | Persisted planning record, unchanged equipment state and provenance |
| [05 MCP capabilities](05-mcp-capabilities.png) | Live discovery of tools, resource and prompt |
| [06 About this Project](06-about-project.png) | Scenario, personas and deliberate limits |
| [07 Explain the Code](07-explain-the-code.png) | Actual source modules and code walkthrough |
| [08 Term Glossary](08-term-glossary.png) | Dedicated Knowledge Base left-menu glossary |
| [09 Tools & Frameworks](09-tools-frameworks.png) | Technologies and their actual project use |
| [10 Check My Understanding](10-understanding.png) | Seven-question architecture assessment |
| [11 API Explorer](11-api-explorer.png) | Every live OpenAPI operation |
| [12 Swagger UI](12-swagger.png) | Generated interactive backend documentation |
| [13 History](13-history.png) | Persisted, actor-scoped request history |
| [14 Administration](14-administration.png) | Admin-only capability controls and local telemetry |
| [15 Mobile equipment](15-equipment-mobile.png) | Responsive 390-pixel console with contained table scrolling |
| [16 Mobile code explanation](16-code-mobile.png) | Responsive Knowledge Base and architecture flow |

Reproduce after `docker compose up --build -d --wait`:

```bash
cd frontend
npm ci
npx playwright install chromium
npm run screenshots
```

The capture script completes a real approval flow and creates one synthetic planning work order. It does not erase existing data. Set `BASE_URL` when using a nondefault UI port.