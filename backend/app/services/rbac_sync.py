from __future__ import annotations

import logging
import uuid

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.rbac import PERMISSIONS, ROLE_DEFINITIONS
from app.models import Permission, Role, RolePermission, UserRole

logger = logging.getLogger(__name__)


def sync_rbac(db: Session) -> None:
    existing = {item.code: item for item in db.scalars(select(Permission)).all()}
    for code, description in PERMISSIONS.items():
        current = existing.get(code)
        if current is None:
            current = Permission(code=code, description=description)
            db.add(current)
            existing[code] = current
        else:
            current.description = description
    db.flush()

    roles = {item.code: item for item in db.scalars(select(Role)).all()}
    for code, (name, _permissions) in ROLE_DEFINITIONS.items():
        current = roles.get(code)
        if current is None:
            current = Role(code=code, name=name)
            db.add(current)
            roles[code] = current
        else:
            current.name = name
    db.flush()

    db.execute(delete(RolePermission))
    for code, (_name, perm_codes) in ROLE_DEFINITIONS.items():
        role = roles[code]
        for perm_code in sorted(perm_codes):
            db.add(RolePermission(role_id=role.id, permission_id=existing[perm_code].id))
    db.flush()


def set_user_roles(db: Session, user_id: uuid.UUID, role_code_list: list[str]) -> None:
    wanted = set(role_code_list)
    rows = list(db.scalars(select(Role).where(Role.code.in_(wanted))).all())
    if len(rows) != len(wanted):
        from app.core.exceptions import AppError

        raise AppError("Указана неизвестная роль", 400, "unknown_role")
    db.execute(delete(UserRole).where(UserRole.user_id == user_id))
    for role in rows:
        db.add(UserRole(user_id=user_id, role_id=role.id))
    db.flush()
