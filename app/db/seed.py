"""Initial default packages (editable later from the admin panel)."""
import asyncio
from sqlalchemy import select
from app.db.base import SessionLocal
from app.db.models import Package

DEFAULTS = [(10, 80000), (20, 129000), (30, 179000), (40, 219000), (50, 259000),
            (60, 299000), (70, 339000), (80, 379000), (90, 409000), (100, 439000)]


async def seed_packages() -> None:
    async with SessionLocal() as s:
        if (await s.execute(select(Package.id).limit(1))).first():
            return
        for i, (gb, price) in enumerate(DEFAULTS):
            s.add(Package(volume_gb=gb, price_toman=price, sort_order=i))
        await s.commit()


if __name__ == "__main__":
    asyncio.run(seed_packages())
