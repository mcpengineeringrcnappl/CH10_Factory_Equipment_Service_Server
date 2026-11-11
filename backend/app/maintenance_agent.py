from typing import TypedDict

from langchain_core.prompts import PromptTemplate
from langgraph.graph import END, START, StateGraph

from .models import Machine, WorkOrderPreview


class MaintenanceState(TypedDict, total=False):
    machine: dict
    preview: dict | None
    summary: str
    workflow: dict


class MaintenanceAgent:
    def __init__(self, adapter):
        self.adapter = adapter
        self.template = PromptTemplate.from_template(
            "{name}: {status}; health {health}/100. Observed {observed_at}. "
            "Source: {source}. This deterministic briefing is based on synthetic observations, not live OT telemetry."
        )

    async def run(self, actor, payload, trace):
        async with self.adapter.connect(actor, payload.workspace, trace) as client:
            async def retrieve(state: MaintenanceState):
                result = await self.adapter.invoke(client, actor, payload.workspace, "machine_status", {"machine_id": payload.machine_id}, trace)
                return {"machine": Machine.model_validate(result).model_dump()}

            async def plan(state: MaintenanceState):
                if payload.intent == "inspect":
                    return {"preview": None}
                result = await self.adapter.invoke(client, actor, payload.workspace, "preview_work_order", {"machine_id": payload.machine_id, "reason": payload.reason}, trace)
                return {"preview": WorkOrderPreview.model_validate(result).model_dump()}

            async def brief(state: MaintenanceState):
                return {"summary": self.template.format(**state["machine"]), "workflow": {"name": "maintenance-planning", "version": "1.0", "nodes": ["retrieve", "preview", "brief"], "mode": "deterministic", "approval": "Host confirmation required for planning records; no equipment controls"}}

            graph = StateGraph(MaintenanceState)
            graph.add_node("retrieve", retrieve)
            graph.add_node("preview", plan)
            graph.add_node("brief", brief)
            graph.add_edge(START, "retrieve")
            graph.add_edge("retrieve", "preview")
            graph.add_edge("preview", "brief")
            graph.add_edge("brief", END)
            return await graph.compile().ainvoke({})