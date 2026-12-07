"""Audit event helper service."""
from __future__ import annotations

import json
from typing import Any, Optional, Tuple, Union

from app.core.logging_config import client_ip_var, request_id_var, sanitize_data
from app.models import AuditEvent, User
from app.repositories.interfaces import UnitOfWorkProtocol


def _serialize_snapshot(data: Any) -> Optional[str]:
    if data is None:
        return None
    return json.dumps(sanitize_data(data), ensure_ascii=False, default=str)


def audit(
    uow: UnitOfWorkProtocol,
    actor: Optional[User],
    action: str,
    entity: Union[Tuple[str, Optional[str]], Any],
    before: Any = None,
    after: Any = None,
    *,
    ip: Optional[str] = None,
    request_id: Optional[str] = None,
) -> AuditEvent:
    """Append an AuditEvent inside the current UoW transaction (caller commits)."""
    if isinstance(entity, tuple):
        entity_type, entity_id = entity[0], entity[1]
    else:
        entity_type = type(entity).__name__
        raw_id = getattr(entity, "id", None)
        entity_id = str(raw_id) if raw_id is not None else None

    evt = AuditEvent(
        actor_user_id=actor.id if actor is not None else None,
        actor_role=actor.role if actor is not None else None,
        action=action,
        entity_type=entity_type,
        entity_id=entity_id,
        before_json=_serialize_snapshot(before),
        after_json=_serialize_snapshot(after),
        ip=ip or client_ip_var.get(),
        request_id=request_id or request_id_var.get(),
    )
    return uow.audit_events.add(evt)
