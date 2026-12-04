"""Optional password gate for running the workshop on a server.

Set XDP_PASSWORD to turn it on. Without it the app behaves as before (local use only).
Set XDP_COOKIE_SECURE=1 when the site is served over HTTPS.
"""

from __future__ import annotations

import base64
import functools
import hashlib
import hmac
import html
import os
import secrets
import threading
import time
from pathlib import Path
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
# Logo, fonts and barcode mark shared with the B Productions website.
BRAND = Path(__file__).with_name("ui") / "brand"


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


@functools.lru_cache(maxsize=None)
def _inline(name: str, mime: str) -> str:
    """A brand file as a data: URL. The sign-in page carries its logo and fonts inside the page itself,
    so nothing under /workshop/static has to be readable before sign-in."""
    try:
        return f"data:{mime};base64," + base64.b64encode((BRAND / name).read_bytes()).decode("ascii")
    except OSError:
        return ""


# Same paper, stone and charcoal as the staff sign-in of the B Productions website (web/nhan-vien.css).
LOGIN_STYLE = """
*{box-sizing:border-box}
body{margin:0;min-height:100vh;display:flex;flex-direction:column;background:#f5f5f3;color:#202224;font:16px/1.6 "Inter","Segoe UI",Roboto,system-ui,Arial,sans-serif}
header{min-height:92px;display:flex;align-items:center;padding:8px max(28px,calc((100vw - 1280px)/2));background:#fff;border-bottom:1px solid #e8e8e5}
header img{display:block;width:112px;height:auto}
header strong{font-size:1.25rem;letter-spacing:.04em}
main{flex:1;display:grid;place-items:start center;padding:44px 20px 72px}
form{width:min(460px,100%);padding:40px;background:#fff;border:1px solid #dededb;border-radius:12px}
.mark{display:block;height:28px;width:50px;margin-bottom:26px;background:#111}
h1{margin:0;font:800 2rem/1.12 "Inter Display","Inter","Segoe UI",sans-serif;letter-spacing:-.035em}
.lead{margin:12px 0 30px;color:#65676b;font-size:.94rem;line-height:1.65}
label{display:block;margin-bottom:10px;font-size:.875rem}
input{font:inherit;width:100%;min-height:48px;padding:12px 14px;border:1px solid #a9abaa;border-radius:5px;color:#202224;background:#fff}
button{font:inherit;font-weight:700;width:100%;min-height:52px;margin-top:22px;padding:14px 25px;border:1px solid #202224;border-radius:5px;background:#202224;color:#fff;cursor:pointer;transition:background .18s ease}
button:hover{background:#111;border-color:#111}
input:focus-visible,button:focus-visible{outline:3px solid #202224;outline-offset:3px}
.err{margin:14px 0 0;color:#b3261e;font-weight:700;font-size:.94rem}
@media (max-width:520px){form{padding:28px 22px}header{min-height:76px}header img{width:96px}}
"""


def _login_assets() -> tuple[str, str, str]:
    """Font faces and barcode mark (CSS), logo (HTML) and page icon (HTML), each left out when its file is missing."""
    faces = "".join(
        f'@font-face{{font-family:"{family}";src:url("{data}") format("woff2");font-weight:{weight};font-display:swap}}'
        for family, weight, name in (("Inter", 400, "fonts/Inter-Regular.woff2"), ("Inter", 700, "fonts/Inter-Bold.woff2"),
                                     ("Inter Display", 800, "fonts/InterDisplay-ExtraBold.woff2"))
        if (data := _inline(name, "font/woff2")))
    if mark := _inline("ma-vach.svg", "image/svg+xml"):
        faces += f'.mark{{-webkit-mask:url("{mark}") 0 0/100% 100% no-repeat;mask:url("{mark}") 0 0/100% 100% no-repeat}}'
    logo = _inline("logo-chu-den-nho.webp", "image/webp")
    logo = f'<img src="{logo}" width="240" height="162" alt="B PRODUCTIONS">' if logo else "<strong>B PRODUCTIONS</strong>"
    icon = _inline("bieu-tuong.png", "image/png")
    return faces, logo, f'<link rel="icon" href="{icon}" type="image/png">' if icon else ""


def login_page(target: str, error: str = "") -> HTMLResponse:
    message = f'<p class="err" role="alert">{html.escape(error)}</p>' if error else ""
    faces, logo, icon = _login_assets()
    return HTMLResponse(f"""<!doctype html><html lang="vi"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><meta name="robots" content="noindex, nofollow">
<title>Đăng nhập | Xưởng dựng phim B PRODUCTIONS</title>{icon}
<style>{faces}{LOGIN_STYLE}</style></head><body>
<header>{logo}</header>
<main><form method="post" action="/workshop/login"><span class="mark" aria-hidden="true"></span>
<h1>Xưởng dựng phim</h1>
<p class="lead">Đăng nhập để dựng phim từ hồ sơ khách đã duyệt: storyboard, clip, logo, nhạc và bản xuất.</p>
<input type="hidden" name="next" value="{html.escape(target)}">
<label for="mat-khau">Mật khẩu</label>
<input type="password" id="mat-khau" name="password" autocomplete="current-password" required autofocus>
{message}
<button type="submit">Đăng nhập</button></form></main></body></html>""",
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
