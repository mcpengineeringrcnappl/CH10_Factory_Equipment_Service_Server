from dataclasses import dataclass
from datetime import datetime, timezone


@dataclass(frozen=True)
class Principal:
    actor: str
    role: str
    workspaces: tuple[str, ...]


IDENTITIES = {
    "demo-engineer": Principal("demo-engineer", "maintenance_engineer", ("plant-north",)),
    "demo-manager": Principal("demo-manager", "plant_manager", ("plant-north", "plant-south")),
    "demo-security": Principal("demo-security", "ot_security", ("plant-north",)),
    "demo-admin": Principal("demo-admin", "administrator", ("plant-north", "plant-south")),
}


class DomainError(Exception):
    def __init__(self, category: str, message: str, status: int = 400):
        super().__init__(message)
        self.category = category
        self.message = message
        self.status = status


def authenticate(token: str) -> Principal:
    if token not in IDENTITIES:
        raise DomainError("unauthenticated", "Select a valid demo identity.", 401)
    return IDENTITIES[token]


def authorize(principal: Principal, workspace: str, *, write: bool = False) -> None:
    if workspace not in principal.workspaces:
        raise DomainError("forbidden", "This identity cannot access this plant.", 403)
    if write and principal.role not in {"maintenance_engineer", "plant_manager", "administrator"}:
        raise DomainError("forbidden", "This role cannot approve maintenance work.", 403)


def machine_fixtures() -> list[dict]:
    observed = datetime.now(timezone.utc).isoformat()
    return [
        {"id": "CNC-104", "workspace": "plant-north", "name": "Precision milling cell", "line": "Machining / 01", "status": "attention", "temperature": 78.4, "vibration": 6.8, "throughput": 142, "health": 68, "sensor": "SEN-104-V", "maintenance_plan": "MP-104: inspect spindle bearing; isolate before service", "observed_at": observed, "source": "sandbox://north/cnc-104"},
        {"id": "ARM-208", "workspace": "plant-north", "name": "Assembly robot", "line": "Assembly / 02", "status": "operational", "temperature": 42.1, "vibration": 1.2, "throughput": 238, "health": 97, "sensor": "SEN-208-V", "maintenance_plan": "MP-208: monthly joint lubrication", "observed_at": observed, "source": "sandbox://north/arm-208"},
        {"id": "PRS-310", "workspace": "plant-north", "name": "Hydraulic forming press", "line": "Forming / 03", "status": "maintenance", "temperature": 35.6, "vibration": 0.4, "throughput": 0, "health": 83, "sensor": "SEN-310-P", "maintenance_plan": "MP-310: replace hydraulic filter under lockout", "observed_at": observed, "source": "sandbox://north/prs-310"},
        {"id": "CNV-412", "workspace": "plant-north", "name": "Packaging conveyor", "line": "Packaging / 04", "status": "operational", "temperature": 38.2, "vibration": 1.8, "throughput": 312, "health": 94, "sensor": "SEN-412-V", "maintenance_plan": "MP-412: weekly belt alignment inspection", "observed_at": observed, "source": "sandbox://north/cnv-412"},
        {"id": "LAT-501", "workspace": "plant-south", "name": "Turning center", "line": "Machining / 01", "status": "operational", "temperature": 48.8, "vibration": 2.1, "throughput": 124, "health": 91, "sensor": "SEN-501-V", "maintenance_plan": "MP-501: coolant service every 500 hours", "observed_at": observed, "source": "sandbox://south/lat-501"},
    ]


def preview_work_order(machine: dict, reason: str) -> dict:
    reason = reason.strip()
    if not 10 <= len(reason) <= 500:
        raise DomainError("validation", "A service reason must contain 10 to 500 characters.", 422)
    return {
        "machine_id": machine["id"],
        "reason": reason,
        "priority": "high" if machine["health"] < 75 else "normal",
        "maintenance_plan": machine["maintenance_plan"],
        "safety": "Planning only. A qualified engineer must apply lockout/tagout before physical work.",
        "side_effect": "Create a planning work order; never operate or stop equipment.",
    }