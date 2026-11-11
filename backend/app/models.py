from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class Contract(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class ServiceRequest(Contract):
    workspace: Literal["plant-north", "plant-south"]
    machine_id: str = Field(pattern=r"^[A-Z]{3}-[0-9]{3}$")
    reason: str = Field(min_length=10, max_length=500)
    intent: Literal["inspect", "plan_service"] = "plan_service"


class ApprovalDecision(Contract):
    workspace: Literal["plant-north", "plant-south"]
    decision: Literal["approve", "reject"]


class Feedback(Contract):
    rating: int = Field(ge=1, le=5)
    reason: str = Field(min_length=3, max_length=500)
    unsafe: bool = False


class CapabilityUpdate(Contract):
    workspace: Literal["plant-north", "plant-south"]
    enabled: bool


class Machine(Contract):
    id: str
    workspace: str
    name: str
    line: str
    status: Literal["operational", "attention", "maintenance"]
    temperature: float
    vibration: float
    throughput: int
    health: int = Field(ge=0, le=100)
    sensor: str
    maintenance_plan: str
    observed_at: str
    source: str


class WorkOrderPreview(Contract):
    machine_id: str
    reason: str
    priority: Literal["high", "normal"]
    maintenance_plan: str
    safety: str
    side_effect: str


class ErrorDetails(Contract):
    category: str
    message: str
    retryable: bool
    correlation_id: str


class ErrorResponse(Contract):
    error: ErrorDetails


class WorkflowMetadata(Contract):
    name: str
    version: str
    nodes: list[str]
    mode: Literal["deterministic"]
    approval: str


class WorkflowData(Contract):
    machine: Machine
    preview: WorkOrderPreview | None
    summary: str
    workflow: WorkflowMetadata
    protocol_version: str
    work_order_id: str | None = None


class RequestRecord(BaseModel):
    id: str
    actor: str
    workspace: str
    status: Literal["pending_approval", "completed", "approved", "rejected"]
    trace_id: str
    created_at: datetime
    data: WorkflowData


class RequestHistory(Contract):
    requests: list[RequestRecord]
    limit: int
    offset: int