import asyncio
import os
import re

os.environ["SECRET_KEY"] = "test-secret-key-test-secret-key-0123456789"
os.environ["SESSION_COOKIE_SECURE"] = "false"

import pytest  # noqa: E402
import pytest_asyncio  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import select  # noqa: E402
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine  # noqa: E402

import app.db.models  # noqa: F401,E402
from app.core.config import get_settings  # noqa: E402
from app.core.security import hash_password  # noqa: E402
from app.db.base import Base, get_session  # noqa: E402
from app.db.enums import AdminRole, TxType  # noqa: E402
from app.db.models import Administrator, AuditLog, FinancialTransaction, Package  # noqa: E402
from app.services.stats import dashboard_stats  # noqa: E402
from app.web.ratelimit import LoginLimiter  # noqa: E402

get_settings.cache_clear()


def test_login_limiter_blocks_and_expires():
    lim = LoginLimiter(max_failures=3, window_seconds=100)
    for t in (1, 2, 3):
        lim.record_failure("ip", now=t)
    assert lim.blocked("ip", now=4)
    assert not lim.blocked("ip", now=500)  # window passed
    lim.record_failure("ip2", now=1)
    lim.reset("ip2")
    assert not lim.blocked("ip2", now=2)


@pytest_asyncio.fixture
async def session():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    async with async_sessionmaker(engine, expire_on_commit=False)() as s:
        yield s
    await engine.dispose()


async def test_profit_formula_and_pending_not_counted(session):
    session.add_all([
        FinancialTransaction(type=TxType.REVENUE, amount_toman=179000),
        FinancialTransaction(type=TxType.SUPPLIER_COST, amount_toman=100000),
        FinancialTransaction(type=TxType.EXPENSE, amount_toman=5000),
        FinancialTransaction(type=TxType.REFUND, amount_toman=1000)])
    await session.commit()
    stats = await dashboard_stats(session)
    assert stats["revenue"] == 179000
    assert stats["profit"] == 179000 - 100000 - 5000 - 1000
    assert stats["orders"] == 0 and stats["pending_payments"] == 0


# ---------- web tests (full request cycle with a temp SQLite file) ----------

@pytest.fixture
def client(tmp_path):
    url = f"sqlite+aiosqlite:///{tmp_path}/web.db"

    async def init():
        engine = create_async_engine(url)
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        async with async_sessionmaker(engine, expire_on_commit=False)() as s:
            s.add_all([
                Administrator(username="boss", password_hash=hash_password("correct-horse-1"),
                              role=AdminRole.OWNER),
                Administrator(username="helper", password_hash=hash_password("correct-horse-2"),
                              role=AdminRole.SUPPORT)])
            await s.commit()
        await engine.dispose()

    asyncio.run(init())

    async def override():
        engine = create_async_engine(url)
        async with async_sessionmaker(engine, expire_on_commit=False)() as s:
            yield s
        await engine.dispose()

    from app.web.main import app
    app.dependency_overrides[get_session] = override
    c = TestClient(app, follow_redirects=False)
    c.db_url = url  # type: ignore[attr-defined]
    yield c
    app.dependency_overrides.clear()


def csrf_of(html: str) -> str:
    return re.search(r'name="csrf_token" value="([^"]+)"', html).group(1)


def login(client, username, password):
    token = csrf_of(client.get("/login").text)
    return client.post("/login", data={"username": username, "password": password,
                                       "csrf_token": token})


def test_anonymous_is_redirected_to_login(client):
    r = client.get("/orders")
    assert r.status_code == 303 and r.headers["location"] == "/login"


def test_login_requires_csrf_and_correct_password(client):
    assert client.post("/login", data={"username": "boss", "password": "x"}).status_code == 403
    assert login(client, "boss", "wrong-password").headers["location"] == "/login"
    assert client.get("/orders").status_code == 303
    assert login(client, "boss", "correct-horse-1").headers["location"] == "/"
    assert client.get("/orders").status_code == 200


def test_support_role_cannot_manage_packages(client):
    login(client, "helper", "correct-horse-2")
    assert client.get("/orders").status_code == 200
    assert client.get("/packages").status_code == 403
    assert client.get("/cards").status_code == 403


def test_owner_adds_package_and_audit_is_written(client):
    login(client, "boss", "correct-horse-1")
    token = csrf_of(client.get("/packages").text)
    bad = client.post("/packages", data={"volume_gb": 10, "price_toman": 80000})
    assert bad.status_code == 403  # missing CSRF token
    ok = client.post("/packages", data={"volume_gb": 10, "price_toman": 80000,
                                        "is_active": "1", "csrf_token": token})
    assert ok.status_code == 303

    async def check():
        engine = create_async_engine(client.db_url)
        async with async_sessionmaker(engine)() as s:
            pkgs = (await s.execute(select(Package))).scalars().all()
            actions = [a.action for a in (await s.execute(select(AuditLog))).scalars()]
        await engine.dispose()
        return pkgs, actions

    pkgs, actions = asyncio.run(check())
    assert [(p.volume_gb, p.price_toman) for p in pkgs] == [(10, 80000)]
    assert "package_created" in actions and "admin_login" in actions
