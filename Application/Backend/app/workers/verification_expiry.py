"""Verification-expiry worker for required seven-day escalation."""

from datetime import datetime, timezone

from ..models import AuditRecord
from ..repository import Repository


def _as_utc(value: datetime) -> datetime:
    """Treat legacy naive timestamps as UTC before comparing deadlines."""
    if value.utcoffset() is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


class VerificationExpiryWorker:
    """Escalate elapsed citizen-verification deadlines exactly once."""

    def __init__(self, repository: Repository) -> None:
        self.repository = repository

    def run_once(self, now: datetime | None = None) -> int:
        current = _as_utc(now) if now is not None else datetime.now(timezone.utc)
        changed = 0
        for incident in self.repository.list_incidents():
            due_at = incident.citizen_verification_due_at
            if incident.lifecycle_status != "AWAITING_CITIZEN_VERIFICATION":
                continue
            if due_at is None or _as_utc(due_at) > current:
                continue
            incident.lifecycle_status = "AWAITING_ADMIN_REVIEW"
            self.repository.save_incident(incident)
            self.repository.add_audit(
                AuditRecord(
                    actor_id=None,
                    action="VERIFICATION_TIMEOUT_ESCALATED",
                    entity_type="incidents",
                    entity_id=incident.id,
                    details={"actor_role": "SYSTEM", "due_at": due_at.isoformat()},
                )
            )
            changed += 1
        return changed
