from types import SimpleNamespace

import pytest_asyncio
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

import app.db.models  # noqa: F401
from app.bot import texts
from app.bot.keyboards.menus import main_menu_kb, packages_kb, valid_url
from app.db.base import Base
from app.db.models import Package, User
from app.services.packages import get_active_package, list_active_packages
from app.services.users import get_or_create_user


@pytest_asyncio.fixture
async def session():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    async with async_sessionmaker(engine, expire_on_commit=False)() as s:
        yield s
    await engine.dispose()


def tg(id_=1, username="ali", first="Ali"):
    return SimpleNamespace(id=id_, username=username, first_name=first)


async def test_user_registered_once(session):
    u1 = await get_or_create_user(session, tg())
    u2 = await get_or_create_user(session, tg())
    assert u1.id == u2.id
    assert len((await session.execute(select(User))).scalars().all()) == 1


async def test_user_profile_updates(session):
    await get_or_create_user(session, tg(username="old"))
    u = await get_or_create_user(session, tg(username="new"))
    assert u.username == "new"


async def test_inactive_packages_hidden(session):
    session.add_all([Package(volume_gb=10, price_toman=80000),
                     Package(volume_gb=20, price_toman=129000, is_active=False)])
    await session.commit()
    active = await list_active_packages(session)
    assert [p.volume_gb for p in active] == [10]
    inactive = (await session.execute(select(Package).where(Package.volume_gb == 20))).scalar_one()
    assert await get_active_package(session, inactive.id) is None


async def test_package_keyboard_only_lists_given_packages(session):
    session.add(Package(volume_gb=30, price_toman=179000))
    await session.commit()
    kb = packages_kb(await list_active_packages(session))
    texts_ = [b.text for row in kb.inline_keyboard for b in row]
    assert any("30" in t and "179,000" in t for t in texts_)


def test_summary_shows_toman():
    assert "179,000 تومان" in texts.package_summary(30, 179000, None)


def test_channel_button_falls_back_when_unset():
    kb = main_menu_kb("")
    flat = [b for row in kb.inline_keyboard for b in row]
    ch = next(b for b in flat if "کانال" in b.text)
    assert ch.url is None and ch.callback_data == "menu:channel"
    assert not valid_url("PLACEHOLDER_CHANNEL_URL")
    assert valid_url("https://t.me/example")
