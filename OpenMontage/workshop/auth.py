"""Optional password gate for running the workshop on a server.

Set XDP_PASSWORD to turn it on. Without it the app behaves as before (local use only).
Set XDP_COOKIE_SECURE=1 when the site is served over HTTPS.
"""

from __future__ import annotations

import hashlib
import hmac
import html
import os
import secrets
import threading
import time
from urllib.parse import quote

from fastapi import Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse

from workshop import vertex

COOKIE = "xdp_session"
LIFETIME = 14 * 24 * 3600
WINDOW, MAX_FAILURES = 15 * 60, 8
# /workshop/intake checks its own key (XDP_INTAKE_TOKEN), see workshop/intake.py.
OPEN_PATHS = {"/workshop/login", "/workshop/api/health", "/workshop/intake"}
_FAILURES: dict[str, list[float]] = {}
_LOCK = threading.Lock()


def password() -> str:
    return os.environ.get("XDP_PASSWORD", "")


def _key() -> bytes:
    path = vertex.home() / "session-secret"
    with _LOCK:
        if not path.is_file():
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(secrets.token_hex(32), encoding="ascii")
        salt = path.read_text(encoding="ascii").strip()
    # Changing XDP_PASSWORD signs everyone out.
    return hashlib.sha256(f"{salt}:{password()}".encode("utf-8")).digest()


def _sign(expiry: int) -> str:
    return f"{expiry}.{hmac.new(_key(), str(expiry).encode(), hashlib.sha256).hexdigest()}"


def valid(token: str | None) -> bool:
    if not token or "." not in token:
        return False
    expiry, _, _ = token.partition(".")
    if not expiry.isdigit() or int(expiry) < time.time():
        return False
    return hmac.compare_digest(token, _sign(int(expiry)))


def _blocked(ip: str) -> bool:
    now = time.time()
    with _LOCK:
        recent = [t for t in _FAILURES.get(ip, []) if now - t < WINDOW]
        _FAILURES[ip] = recent
        return len(recent) >= MAX_FAILURES


def _fail(ip: str) -> None:
    with _LOCK:
        _FAILURES.setdefault(ip, []).append(time.time())


def _safe_next(target: str | None) -> str:
    return target if target and target.startswith("/") and not target.startswith("//") else "/workshop"


def login_page(target: str, error: str = "") -> HTMLResponse:
    message = f'<p class="err">{html.escape(error)}</p>' if error else ""
    return HTMLResponse(f"""<!doctype html><html lang="vi"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Xưởng Dựng Phim · Đăng nhập</title>
<style>body{{font-family:system-ui,sans-serif;background:#111;color:#eee;display:grid;place-items:center;min-height:100vh;margin:0}}
form{{background:#1c1c1e;padding:32px;border-radius:14px;width:min(340px,90vw);display:grid;gap:14px}}
input,button{{font:inherit;padding:10px 12px;border-radius:8px;border:1px solid #444;background:#111;color:#eee}}
button{{background:#e8e8e8;color:#111;border:0;font-weight:600;cursor:pointer}}.err{{color:#ff8a80;margin:0}}h1{{margin:0;font-size:20px}}</style>
</head><body><form method="post" action="/workshop/login"><h1>Xưởng Dựng Phim</h1>{message}
<input type="hidden" name="next" value="{html.escape(target)}">
<input type="password" name="password" placeholder="Mật khẩu" autocomplete="current-password" required autofocus>
<button type="submit">Đăng nhập</button></form></body></html>""",
                        headers={"Cache-Control": "no-store"})


def install(app) -> None:
    if not password():
        return

    @app.middleware("http")
    async def require_login(request: Request, call_next):
        path = request.url.path
        if path in OPEN_PATHS or valid(request.cookies.get(COOKIE)):
            return await call_next(request)
        if path.startswith("/workshop/api/") or request.method != "GET":
            return JSONResponse({"detail": "Cần đăng nhập Xưởng Dựng."}, status_code=401)
        target = path + (f"?{request.url.query}" if request.url.query else "")
        return RedirectResponse(f"/workshop/login?next={quote(target, safe='')}", status_code=303)

    @app.get("/workshop/login")
    def login_form(next: str | None = None):  # noqa: A002
        return login_page(_safe_next(next))

    @app.post("/workshop/login")
    async def login(request: Request):
        ip = request.client.host if request.client else "?"
        form = await request.form()
        target = _safe_next(str(form.get("next") or ""))
        if _blocked(ip):
            return login_page(target, "Sai quá nhiều lần. Hãy thử lại sau 15 phút.")
        if not hmac.compare_digest(str(form.get("password") or "").encode(), password().encode()):
            _fail(ip)
            time.sleep(.4)
            return login_page(target, "Mật khẩu không đúng.")
        response = RedirectResponse(target, status_code=303)
        response.set_cookie(COOKIE, _sign(int(time.time()) + LIFETIME), max_age=LIFETIME, httponly=True,
                            samesite="strict", secure=os.environ.get("XDP_COOKIE_SECURE") == "1", path="/")
        return response

    @app.get("/workshop/logout")
    def logout():
        response = RedirectResponse("/workshop/login", status_code=303)
        response.delete_cookie(COOKIE, path="/")
        return response
