"""Audit-log helper. Call inside the same transaction as the change."""

from __future__ import annotations

import uuid

from sqlalchemy.orm import Session

from .models import AuditLog, User


def log_action(
    db: Session,
    user: User,
    entity_type: str,
    entity_id: uuid.UUID | None,
    action: str,
    old_value: dict | None = None,
    new_value: dict | None = None,
) -> None:
    db.add(
        AuditLog(
            organization_id=user.organization_id,
            user_id=user.id,
            entity_type=entity_type,
            entity_id=entity_id,
            action=action,
            old_value=old_value,
            new_value=new_value,
        )
    )
