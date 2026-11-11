import asyncio
import json
import sys
import time
from contextlib import asynccontextmanager
from pathlib import Path

from mcp import Client
from mcp.client.stdio import StdioServerParameters
from mcp.shared.exceptions import MCPError

from .domain import DomainError
from .store import CAPABILITIES, PROTOCOL_VERSION, Store


class MCPAdapter:
    def __init__(self, store: Store, tracer):
        self.store = store
        self.tracer = tracer
        self.failures = 0
        self.retry_after = 0.0

    @asynccontextmanager
    async def connect(self, actor: str, workspace: str, trace: str):
        self.store.guard(actor, workspace)
        if self.failures >= 3 and time.monotonic() < self.retry_after:
            raise DomainError("dependency_unavailable", "MCP circuit is cooling down; retry in 15 seconds.", 503)
        params = StdioServerParameters(command=sys.executable, cwd=Path(__file__).resolve().parent.parent,
            args=["-m", "app.equipment_mcp", "--actor", actor, "--workspace", workspace, "--trace", trace],
            env={"DATABASE_URL": self.store.dsn, "PYTHONUNBUFFERED": "1", "PYTHONDONTWRITEBYTECODE": "1", "LANGSMITH_TRACING": "false", "LANGCHAIN_TRACING_V2": "false"})
        try:
            async with asyncio.timeout(20):
                async with Client(params, read_timeout_seconds=8) as client:
                    if client.protocol_version != PROTOCOL_VERSION:
                        raise DomainError("protocol_mismatch", "MCP negotiated an unapproved protocol baseline.", 502)
                    yield client
            self.failures = 0
        except ExceptionGroup as error:
            def leaves(group):
                for child in group.exceptions:
                    if isinstance(child, BaseExceptionGroup):
                        yield from leaves(child)
                    else:
                        yield child

            errors = list(leaves(error))
            domain_errors = [item for item in errors if isinstance(item, DomainError)]
            if domain_errors:
                raise domain_errors[0] from error
            if any(isinstance(item, (TimeoutError, OSError, MCPError)) for item in errors):
                self.failures += 1
                self.retry_after = time.monotonic() + 15
                raise DomainError("dependency_unavailable", "Equipment MCP session failed; retry safely.", 503) from error
            raise
        except (TimeoutError, OSError, MCPError) as error:
            self.failures += 1
            self.retry_after = time.monotonic() + 15
            raise DomainError("dependency_unavailable", "Equipment MCP server is unavailable; retry safely.", 503) from error

    async def invoke(self, client, actor, workspace, name, arguments, trace):
        if name not in CAPABILITIES or CAPABILITIES[name][0] != "tool":
            raise DomainError("forbidden", "Unapproved tool.", 403)
        self.store.guard(actor, workspace, name, write=name == "decide_work_order")
        outcome = "failed"
        try:
            with self.tracer.start_as_current_span("mcp.tools.call") as span:
                span.set_attribute("rpc.method", "tools/call")
                span.set_attribute("factory.capability", name)
                result = await client.call_tool(name, arguments)
            if result.is_error:
                text = "\n".join(item.text for item in result.content if item.type == "text")
                try:
                    detail = json.loads(text.removeprefix(f"Error executing tool {name}: "))
                except json.JSONDecodeError as error:
                    raise DomainError("provider_contract", "MCP returned an invalid error contract.", 502) from error
                raise DomainError(detail.get("category", "provider_error"), detail.get("message", "MCP tool failed."), int(detail.get("status", 502)))
            if not isinstance(result.structured_content, dict):
                raise DomainError("provider_contract", "MCP returned no structured result.", 502)
            outcome = "completed"
            return result.structured_content
        finally:
            self.store.record_event(actor, workspace, "tool." + name, arguments.get("request_id", arguments.get("machine_id", workspace)), outcome, trace)

    async def catalogue(self, actor, workspace, trace):
        async with self.connect(actor, workspace, trace) as client:
            tools = (await client.list_tools()).tools
            resources = (await client.list_resource_templates()).resource_templates
            prompts = (await client.list_prompts()).prompts
            found = [{"name": item.name, "kind": "tool", "description": item.description, "input_schema": item.input_schema, "output_schema": item.output_schema, "annotations": item.annotations.model_dump(mode="json") if item.annotations else {}} for item in tools]
            found += [{"name": item.name, "kind": "resource", "description": item.description or CAPABILITIES["machine_resource"][1], "uri": str(item.uri_template), "input_schema": {}} for item in resources]
            found += [{"name": item.name, "kind": "prompt", "description": item.description, "input_schema": {arg.name: "string" for arg in item.arguments or []}, "version": "1.0"} for item in prompts]
            if {item["name"] for item in found} != set(CAPABILITIES):
                raise DomainError("provider_contract", "MCP registry differs from the approved capability catalogue.", 502)
            config = self.store.configurations(actor, workspace)
            return [{**item, "enabled": config[item["name"]], "owner": "Plant reliability engineering", "side_effect": CAPABILITIES[item["name"]][2], "protocol_version": client.protocol_version} for item in found if config[item["name"]]]

    async def read_resource(self, actor, workspace, machine_id, trace):
        async with self.connect(actor, workspace, trace) as client:
            result = await client.read_resource(f"equipment://{workspace}/machines/{machine_id}")
            if len(result.contents) != 1 or not hasattr(result.contents[0], "text"):
                raise DomainError("provider_contract", "Invalid machine resource representation.", 502)
            return json.loads(result.contents[0].text)

    async def prompt(self, actor, workspace, machine_id, trace):
        async with self.connect(actor, workspace, trace) as client:
            result = await client.get_prompt("maintenance_brief", {"machine_id": machine_id})
            return {"name": "maintenance_brief", "version": "1.0", "owner": "Plant reliability engineering", "messages": [message.model_dump(mode="json") for message in result.messages]}