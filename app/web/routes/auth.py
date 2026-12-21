from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import RedirectResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import hash_password, verify_password
from app.db.base import get_session
from app.db.models import Administrator
from app.services.audit import log_action
from app.web.deps import current_admin, flash, render, verify_csrf
from app.web.ratelimit import login_limiter

router = APIRouter()
_DUMMY_HASH = hash_password("not-a-real-password")  # keeps timing equal for unknown users


def _client_key(request: Request) -> str:
    return request.client.host if request.client else "unknown"


@router.get("/login")
async def login_page(request: Request):
    if request.session.get("admin_id"):
        return RedirectResponse("/", status_code=303)
    return render(request, "login.html")


@router.post("/login", dependencies=[Depends(verify_csrf)])
async def login(request: Request, username: str = Form(""), password: str = Form(""),
                session: AsyncSession = Depends(get_session)):
    key = _client_key(request)
    if login_limiter.blocked(key):
        flash(request, "تعداد تلاش‌های ناموفق زیاد بود. چند دقیقه بعد دوباره تلاش کنید.", "err")
        return RedirectResponse("/login", status_code=303)
    admin = (await session.execute(
        select(Administrator).where(Administrator.username == username.strip().lower())
    )).scalar_one_or_none()
    ok = verify_password(admin.password_hash if admin else _DUMMY_HASH, password)
    if not (admin and ok and admin.is_active):
        login_limiter.record_failure(key)
        flash(request, "نام کاربری یا رمز عبور اشتباه است.", "err")
        return RedirectResponse("/login", status_code=303)
    login_limiter.reset(key)
    request.session.clear()  # new session on login (prevents session fixation)
    request.session["admin_id"] = admin.id
    log_action(session, admin.id, "admin_login")
    await session.commit()
    return RedirectResponse("/", status_code=303)


@router.post("/logout", dependencies=[Depends(verify_csrf)])
async def logout(request: Request, admin: Administrator = Depends(current_admin),
                 session: AsyncSession = Depends(get_session)):
    log_action(session, admin.id, "admin_logout")
    await session.commit()
    request.session.clear()
    return RedirectResponse("/login", status_code=303)
