import secrets
import time
from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy.orm import Session

from db import get_db
from models import User
from schemas import (
    LoginRequest,
    LoginRequiresOtpResponse,
    Token,
    UserCreate,
    UserRead,
    VerifyAdminOtpRequest,
)
from security import (
    ACCESS_TOKEN_EXPIRE_MINUTES,
    authenticate_user,
    create_access_token,
    get_current_user,
    get_password_hash,
)


router = APIRouter(prefix="/api/auth", tags=["auth"])

# Admin OTP is stored per pending session so concurrent admin logins don't clobber one
# another. Every pending session is a dict {email, otp, created_at} keyed by a random
# session_id that is handed back to the client.
_admin_pending_sessions: dict[str, dict] = {}
_ADMIN_SESSION_TTL = 300  # 5 minutes


# ---------------------------------------------------------------------------
# Rate limiting (in-process, IP-keyed) for login + OTP endpoints
# ---------------------------------------------------------------------------
# Small sliding-window counter. Good enough for a single-process demo and for
# keeping brute-force attempts expensive. For multi-process deployments swap
# this for Redis-backed slowapi/limits.

_rate_limit_buckets: dict[str, list[float]] = {}
_LOGIN_RATE_LIMIT = (10, 60.0)   # 10 login attempts per 60s per IP
_OTP_RATE_LIMIT = (10, 60.0)     # 10 OTP verification attempts per 60s per IP


# Client ip.
def _client_ip(request: Request) -> str:
    # Respect X-Forwarded-For when present (first hop = client)
    fwd = request.headers.get("x-forwarded-for")
    if fwd:
        return fwd.split(",")[0].strip()
    if request.client and request.client.host:
        return request.client.host
    return "unknown"


# Enforce rate limit.
def _enforce_rate_limit(key: str, max_calls: int, window_sec: float) -> None:
    now = time.time()
    bucket = _rate_limit_buckets.setdefault(key, [])
    cutoff = now - window_sec
    # Drop timestamps outside the window
    while bucket and bucket[0] < cutoff:
        bucket.pop(0)
    if len(bucket) >= max_calls:
        retry_in = int(window_sec - (now - bucket[0])) + 1
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Too many attempts. Try again in {retry_in} seconds.",
            headers={"Retry-After": str(retry_in)},
        )
    bucket.append(now)


# Generate otp.
def _generate_otp() -> str:
    # Cryptographically strong: secrets.randbelow avoids PRNG predictability.
    return f"{secrets.randbelow(1_000_000):06d}"


# Create pending admin session.
def _create_pending_admin_session(email: str) -> tuple[str, str]:
    """Create a pending session and return (session_id, otp)."""
    session_id = secrets.token_urlsafe(24)
    otp = _generate_otp()
    _admin_pending_sessions[session_id] = {
        "email": email,
        "otp": otp,
        "created_at": time.time(),
    }
    return session_id, otp


# Consume pending admin session.
def _consume_pending_admin_session(session_id: str, provided_otp: str) -> str | None:
    """
    Validate session + OTP atomically.
    Returns the email on success. On failure returns None without removing the session
    (so the user can retry the OTP) EXCEPT if the session is expired, in which case it
    is removed. A successful match removes the session (one-time use).
    """
    data = _admin_pending_sessions.get(session_id)
    if not data:
        return None
    if time.time() - data["created_at"] > _ADMIN_SESSION_TTL:
        _admin_pending_sessions.pop(session_id, None)
        return None
    if (provided_otp or "").strip() != data["otp"]:
        return None
    _admin_pending_sessions.pop(session_id, None)
    return data["email"]


# Register user.
@router.post("/register", response_model=UserRead)
def register_user(user_in: UserCreate, db: Session = Depends(get_db)) -> UserRead:
    """
    Public self-registration endpoint.

    Always creates an **employee** account regardless of any `role` field
    sent by the client, to prevent privilege escalation. Admin accounts
    must be provisioned via `backend/scripts/create_admin.py` or by an
    existing admin through `/api/admin/employees` endpoints.
    """
    existing = db.query(User).filter(User.email == user_in.email).first()
    if existing:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="User with this email already exists",
        )

    user = User(
        email=user_in.email,
        full_name=user_in.full_name,
        role="employee",
        hashed_password=get_password_hash(user_in.password),
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


# Login.
@router.post("/login", response_model=Token)
def login(
    request: Request,
    form_data: OAuth2PasswordRequestForm = Depends(),
    db: Session = Depends(get_db),
) -> Token:
    """
    OAuth2-compatible login endpoint that returns a JWT access token.

    The frontend can either submit form-encoded credentials or you can
    adapt this to accept JSON by using `LoginRequest` instead of
    `OAuth2PasswordRequestForm`.
    """
    _enforce_rate_limit(f"login:{_client_ip(request)}", *_LOGIN_RATE_LIMIT)
    user = authenticate_user(db, email=form_data.username, password=form_data.password)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect email or password",
            headers={"WWW-Authenticate": "Bearer"},
        )

    access_token_expires = timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    access_token = create_access_token(
        data={"sub": user.email},
        expires_delta=access_token_expires,
    )
    return Token(access_token=access_token)


# Purpose: JSON login with immediate JWT for employees; admins get a pending session id for OTP step.
# Used by: src/pages/Login.tsx (and any client posting /api/auth/login-json).
# Flow: Rate limit → authenticate → if admin, create pending session + OTP; else issue access token.
@router.post("/login-json")
def login_json(payload: LoginRequest, request: Request, db: Session = Depends(get_db)):
    """
    JSON-based login. Employees get a token immediately.
    Administrators must complete a second step: OTP (generated only on this attempt).
    """
    _enforce_rate_limit(f"login:{_client_ip(request)}", *_LOGIN_RATE_LIMIT)
    user = authenticate_user(db, email=payload.email, password=payload.password)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect email or password",
            headers={"WWW-Authenticate": "Bearer"},
        )

    if user.role != "admin":
        access_token_expires = timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
        access_token = create_access_token(
            data={"sub": user.email},
            expires_delta=access_token_expires,
        )
        return Token(access_token=access_token)

    session_id, otp = _create_pending_admin_session(user.email)
    print("\n" + "=" * 50)
    print("  ADMIN LOGIN OTP (port 3000):", otp)
    print("  Enter this code on the login page.")
    print("=" * 50 + "\n")
    return LoginRequiresOtpResponse(session_id=session_id)


# Verify admin otp.
@router.post("/verify-admin-otp", response_model=Token)
def verify_admin_otp(
    payload: VerifyAdminOtpRequest,
    request: Request,
    db: Session = Depends(get_db),
) -> Token:
    """
    Second step for admin login: verify OTP and return JWT.
    OTP is the 6-digit code printed in the backend terminal when the admin attempted login.
    """
    _enforce_rate_limit(f"otp:{_client_ip(request)}", *_OTP_RATE_LIMIT)
    email = _consume_pending_admin_session(payload.session_id, payload.otp or "")
    if not email:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid OTP or expired session. Please log in again.",
        )
    access_token_expires = timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    access_token = create_access_token(
        data={"sub": email},
        expires_delta=access_token_expires,
    )
    return Token(access_token=access_token)


# Read current user.
@router.get("/me", response_model=UserRead)
def read_current_user(current_user: User = Depends(get_current_user)) -> UserRead:
    return current_user

