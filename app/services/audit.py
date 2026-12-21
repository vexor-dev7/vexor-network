from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import AuditLog


def log_action(session: AsyncSession, admin_id: int | None, action: str,
               target: str | None = None, detail: str | None = None) -> None:
    """Queue an audit row; it commits together with the action it describes.
    Never put secrets (passwords, VPN configs) in `detail`."""
    session.add(AuditLog(admin_id=admin_id, action=action, target=target,
                         detail=(detail or "")[:500] or None))
