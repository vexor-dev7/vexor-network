import secrets
from pathlib import Path

from fastapi import Depends, Form, HTTPException, Request
from fastapi.templating import Jinja2Templates
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.base import get_session
from app.db.enums import AdminRole, OrderStatus, PaymentStatus
from app.db.models import Administrator
from app.web import labels

templates = Jinja2Templates(directory=str(Path(__file__).parent / "templates"))
templates.env.filters["dt"] = labels.dt
templates.env.filters["toman"] = labels.toman
templates.env.globals.update(STATUS_FA=labels.STATUS_FA, PAYMENT_FA=labels.PAYMENT_FA,
                             ROLE_FA=labels.ROLE_FA)

ALL_ROLES = (AdminRole.OWNER, AdminRole.OPERATOR, AdminRole.SUPPORT)


class LoginRequired(Exception):
    pass


def csrf_token(request: Request) -> str:
    token = request.session.get("csrf")
    if not token:
        token = secrets.token_urlsafe(32)
        request.session["csrf"] = token
    return token


async def verify_csrf(request: Request, csrf_token: str = Form("")) -> None:
    expected = request.session.get("csrf", "")
    if not expected or not secrets.compare_digest(expected, csrf_token):
        raise HTTPException(status_code=403, detail="CSRF token invalid")


async def current_admin(request: Request,
                        session: AsyncSession = Depends(get_session)) -> Administrator:
    admin_id = request.session.get("admin_id")
    if not admin_id:
        raise LoginRequired()
    admin = await session.get(Administrator, admin_id)
    if admin is None or not admin.is_active:  # deactivated admins lose access immediately
        request.session.clear()
        raise LoginRequired()
    return admin


def require_role(*roles: AdminRole):
    async def dependency(admin: Administrator = Depends(current_admin)) -> Administrator:
        if admin.role not in roles:
            raise HTTPException(status_code=403, detail="شما به این بخش دسترسی ندارید.")
        return admin
    return dependency


def flash(request: Request, message: str, kind: str = "ok") -> None:
    request.session.setdefault("flash", []).append([kind, message])


def render(request: Request, name: str, admin: Administrator | None = None,
           status_code: int = 200, **context):
    flashes = request.session.pop("flash", [])
    context.update(admin=admin, csrf=csrf_token(request), flashes=flashes,
                   order_statuses=[(s.value, labels.STATUS_FA[s]) for s in OrderStatus],
                   payment_statuses=list(PaymentStatus))
    return templates.TemplateResponse(request, name, context, status_code=status_code)


def like_pattern(q: str) -> str:
    q = q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{q}%"
