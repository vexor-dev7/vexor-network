"""Owner-only editing of bot texts and menu buttons."""
from fastapi import APIRouter, Depends, Request
from fastapi.responses import RedirectResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.base import get_session
from app.db.enums import AdminRole
from app.db.models import Administrator, ApplicationSetting
from app.services import settings as bot_settings
from app.services.audit import log_action
from app.web.deps import flash, render, require_role, verify_csrf

router = APIRouter()
owner_only = require_role(AdminRole.OWNER)


@router.get("/settings")
async def page(request: Request, admin: Administrator = Depends(owner_only),
               session: AsyncSession = Depends(get_session)):
    return render(request, "settings.html", admin, v=await bot_settings.load(session),
                  texts=bot_settings.TEXTS, buttons=bot_settings.BUTTONS)


@router.post("/settings", dependencies=[Depends(verify_csrf)])
async def save(request: Request, admin: Administrator = Depends(owner_only),
               session: AsyncSession = Depends(get_session)):
    form = await request.form()
    old = await bot_settings.load(session)
    new = {}
    for key in old:
        if key.startswith("show_"):
            new[key] = "1" if form.get(key) else "0"
        elif key in form:
            new[key] = str(form[key]).replace("\r\n", "\n").strip()
    error = None
    for key, (label, _) in bot_settings.TEXTS.items():
        text = new.get(key, old[key])
        if not text or len(text) > 3500 or not bot_settings.valid_html(text):
            error = f"متن «{label}» خالی، خیلی بلند یا دارای تگ نادرست است."
    if any(not new.get(f"btn_{k}", "x") or len(new.get(f"btn_{k}", "")) > 40
           for k in bot_settings.BUTTONS):
        error = "اسم دکمه‌ها باید بین ۱ تا ۴۰ حرف باشد."
    name = new.get("support_username", "").lstrip("@")
    if not (name.replace("_", "").isalnum() and name.isascii()):
        error = "آیدی پشتیبانی معتبر نیست."
    if error:
        flash(request, error + " چیزی ذخیره نشد.", "err")
    else:
        changed = [k for k in new if new[k] != old[k]]
        for key in changed:
            await session.merge(ApplicationSetting(key=key, value=new[key]))
        log_action(session, admin.id, "settings_updated", "settings", ", ".join(changed))
        await session.commit()
        flash(request, "ذخیره شد.")
    return RedirectResponse("/settings", status_code=303)
