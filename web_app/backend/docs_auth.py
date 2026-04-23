"""
Two-step protection for /docs: username+password (User DB) then OTP.
OTP is printed in the terminal where the backend runs.
"""
import random
import secrets
from typing import Set

from fastapi import Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.types import ASGIApp

from db import SessionLocal
from security import authenticate_user


DOCS_SESSION_COOKIE = "docs_session"
DOCS_SESSION_MAX_AGE = 3600  # 1 hour

# In-memory state: current OTP (str) and set of valid session tokens
_current_otp: str = ""
_docs_tokens: Set[str] = set()


# Generate otp.
def _generate_otp() -> str:
    global _current_otp
    _current_otp = str(random.randint(100000, 999999))
    return _current_otp


# Print otp to terminal.
def print_otp_to_terminal() -> str:
    otp = _generate_otp()
    print("\n" + "=" * 50)
    print("  DOCS OTP (use for localhost:8000/docs):", otp)
    print("=" * 50 + "\n")
    return otp


# Issue docs token.
def _issue_docs_token() -> str:
    token = secrets.token_urlsafe(32)
    _docs_tokens.add(token)
    return token


# Is valid docs token.
def _is_valid_docs_token(token: str | None) -> bool:
    return token is not None and token in _docs_tokens


LOGIN_HTML = """
<!DOCTYPE html>
<html>
<head>
  <meta charset="utf-8">
  <title>Docs login</title>
  <style>
    body {{ font-family: system-ui; max-width: 400px; margin: 60px auto; padding: 20px; }}
    h1 {{ font-size: 1.25rem; }}
    input, button {{ width: 100%; padding: 10px; margin: 8px 0; box-sizing: border-box; }}
    button {{ background: #2563eb; color: white; border: none; cursor: pointer; }}
    .error {{ color: #b91c1c; font-size: 0.875rem; margin-top: 4px; }}
  </style>
</head>
<body>
  <h1>API Docs login</h1>
  <p>Step 1: Enter your account credentials.</p>
  <form method="post" action="/docs-auth">
    <input type="hidden" name="step" value="password">
    <label>Email (username)</label>
    <input type="text" name="email" required placeholder="you@example.com">
    <label>Password</label>
    <input type="password" name="password" required placeholder="••••••••">
    <button type="submit">Continue</button>
  </form>
  <p class="error">{error}</p>
</body>
</html>
"""

OTP_HTML = """
<!DOCTYPE html>
<html>
<head>
  <meta charset="utf-8">
  <title>Docs OTP</title>
  <style>
    body {{ font-family: system-ui; max-width: 400px; margin: 60px auto; padding: 20px; }}
    h1 {{ font-size: 1.25rem; }}
    input, button {{ width: 100%; padding: 10px; margin: 8px 0; box-sizing: border-box; }}
    button {{ background: #2563eb; color: white; border: none; cursor: pointer; }}
    .hint {{ font-size: 0.875rem; color: #6b7280; margin-top: 4px; }}
    .error {{ color: #b91c1c; font-size: 0.875rem; margin-top: 4px; }}
  </style>
</head>
<body>
  <h1>API Docs – OTP</h1>
  <p>Step 2: Enter the one-time code shown in the <strong>terminal where the backend is running</strong>.</p>
  <form method="post" action="/docs-auth">
    <input type="hidden" name="step" value="otp">
    <label>OTP</label>
    <input type="text" name="otp" required placeholder="123456" maxlength="6" pattern="[0-9]*" inputmode="numeric">
    <button type="submit">Open docs</button>
  </form>
  <p class="hint">Check the backend server console for the 6-digit code.</p>
  <p class="error">{error}</p>
</body>
</html>
"""


class DocsAuthMiddleware(BaseHTTPMiddleware):
    """Redirects unauthenticated /docs and /openapi.json; allows /docs-login and /docs-auth."""

    # Init.
    def __init__(self, app: ASGIApp):
        super().__init__(app)

    # Async: dispatch.
    async def dispatch(self, request: Request, call_next):
        path = request.scope.get("path", "")
        cookie_token = request.cookies.get(DOCS_SESSION_COOKIE)

        if path in ("/docs-login", "/docs-auth") or request.method == "POST" and path == "/docs-auth":
            return await call_next(request)

        path_normalized = path.rstrip("/") or "/"
        if path_normalized in ("/docs", "/openapi.json", "/redoc"):
            if not _is_valid_docs_token(cookie_token):
                if path_normalized in ("/docs", "/redoc"):
                    return RedirectResponse(url="/docs-login", status_code=302)
                return Response(content='{"detail":"Unauthorized"}', status_code=401, media_type="application/json")
        return await call_next(request)


# Async: docs login page.
async def docs_login_page(_request: Request) -> HTMLResponse:
    """Serves the username/password form."""
    return HTMLResponse(LOGIN_HTML.format(error=""))


# Purpose: Complete the two-step /docs gate (DB credentials, then OTP) and set the docs session cookie.
# Used by: main.py route POST /docs-auth → docs_auth_post.
# Flow: Validate user, print OTP to server console, on OTP match issue token cookie and redirect to /docs.
async def docs_auth_post(request: Request) -> Response:
    """Handles POST from login form (step=password) and OTP form (step=otp)."""
    form = await request.form()
    step = form.get("step", "")

    if step == "password":
        email = (form.get("email") or "").strip()
        password = form.get("password") or ""
        if not email or not password:
            return HTMLResponse(LOGIN_HTML.format(error="Email and password required."), status_code=400)
        db = SessionLocal()
        try:
            user = authenticate_user(db, email=email, password=password)
            if not user:
                return HTMLResponse(LOGIN_HTML.format(error="Invalid email or password."), status_code=401)
            print_otp_to_terminal()
            return HTMLResponse(OTP_HTML.format(error=""))
        finally:
            db.close()

    if step == "otp":
        otp = (form.get("otp") or "").strip()
        if otp != _current_otp:
            return HTMLResponse(OTP_HTML.format(error="Invalid OTP. Check the backend terminal for the current code."), status_code=401)
        token = _issue_docs_token()
        response = RedirectResponse(url="/docs", status_code=302)
        response.set_cookie(
            key=DOCS_SESSION_COOKIE,
            value=token,
            max_age=DOCS_SESSION_MAX_AGE,
            path="/",
            httponly=True,
            samesite="lax",
        )
        return response

    return RedirectResponse(url="/docs-login", status_code=302)

