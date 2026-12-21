from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Package


async def list_active_packages(session: AsyncSession) -> list[Package]:
    """Only active packages are ever shown to customers."""
    res = await session.execute(
        select(Package).where(Package.is_active.is_(True))
        .order_by(Package.sort_order, Package.volume_gb))
    return list(res.scalars())


async def get_active_package(session: AsyncSession, package_id: int) -> Package | None:
    res = await session.execute(
        select(Package).where(Package.id == package_id, Package.is_active.is_(True)))
    return res.scalar_one_or_none()
