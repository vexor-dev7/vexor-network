from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.sessions import SessionMiddleware

from app.core.config import get_settings
from app.web.deps import LoginRequired
from app.web.routes import auth, catalog, dashboard, fulfillment, settings as settings_page

settings = get_settings()
if len(settings.secret_key) < 32 or settings.secret_key.startswith(("CHANGE_ME", "dev-only")):
    raise RuntimeError("SECRET_KEY must be a random string of at least 32 characters "
                       "(see .env.example).")

app = FastAPI(title="VEXOR NETWORK Admin", docs_url=None, redoc_url=None, openapi_url=None)
app.add_middleware(SessionMiddleware, secret_key=settings.secret_key,
                   session_cookie="vexor_session", max_age=8 * 3600, same_site="lax",
                   https_only=settings.session_cookie_secure)


@app.middleware("http")
async def security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "same-origin"
    response.headers["Cache-Control"] = "no-store"
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; img-src 'self' data:; style-src 'self'; "
        "form-action 'self'; frame-ancestors 'none'")
    return response


@app.exception_handler(LoginRequired)
async def login_required_handler(request: Request, exc: LoginRequired):
    return RedirectResponse("/login", status_code=303)


app.mount("/static", StaticFiles(directory=str(Path(__file__).parent / "static")), name="static")
app.include_router(auth.router)
app.include_router(dashboard.router)
app.include_router(catalog.router)
app.include_router(fulfillment.router)
app.include_router(settings_page.router)
