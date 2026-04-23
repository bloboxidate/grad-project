import logging
import os
import secrets as _secrets
from datetime import datetime, timedelta, timezone
from typing import Any, Optional

from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from jose import JWTError, jwt
from passlib.context import CryptContext
from sqlalchemy.orm import Session

from db import get_db
from models import User


_log = logging.getLogger(__name__)

# JWT signing key. MUST be provided via the JWT_SECRET_KEY env var in any
# non-dev deployment. If missing we generate a throwaway random key at startup
# (tokens will then be invalidated on every restart) and emit a loud warning —
# unless ``APP_ENV=production``, in which case we refuse to start.
_APP_ENV = os.getenv("APP_ENV", "development").strip().lower()
_MIN_SECRET_LEN = 32
SECRET_KEY = os.getenv("JWT_SECRET_KEY", "").strip()

if _APP_ENV == "production":
    if not SECRET_KEY:
        raise RuntimeError(
            "Refusing to start: APP_ENV=production but JWT_SECRET_KEY is not set. "
            "Generate one with `python -c \"import secrets; print(secrets.token_urlsafe(48))\"` "
            "and export it before starting the server."
        )
    if len(SECRET_KEY) < _MIN_SECRET_LEN:
        raise RuntimeError(
            f"Refusing to start: JWT_SECRET_KEY is too short ({len(SECRET_KEY)} chars). "
            f"Use at least {_MIN_SECRET_LEN} characters of high-entropy random data."
        )
    if SECRET_KEY.lower() in {"changeme", "dev", "development", "secret", "password"}:
        raise RuntimeError(
            "Refusing to start: JWT_SECRET_KEY appears to be a placeholder value. "
            "Set a real cryptographic secret in production."
        )
elif not SECRET_KEY:
    SECRET_KEY = _secrets.token_urlsafe(48)
    _log.warning(
        "JWT_SECRET_KEY is not set. Generated an ephemeral secret; all tokens "
        "will be invalidated on restart. Set JWT_SECRET_KEY (and APP_ENV=production) "
        "for production."
    )

ALGORITHM = os.getenv("JWT_ALGORITHM", "HS256")
ACCESS_TOKEN_EXPIRE_MINUTES = int(os.getenv("ACCESS_TOKEN_EXPIRE_MINUTES", "60"))


# Use PBKDF2-SHA256 for password hashing to avoid bcrypt-specific
# backend/version issues and 72-byte password length limits.
pwd_context = CryptContext(schemes=["pbkdf2_sha256"], deprecated="auto")

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/auth/login")


# Verify password.
def verify_password(plain_password: str, hashed_password: str) -> bool:
    return pwd_context.verify(plain_password, hashed_password)


# Get password hash.
def get_password_hash(password: str) -> str:
    return pwd_context.hash(password)


# Create access token.
def create_access_token(data: dict[str, Any], expires_delta: Optional[timedelta] = None) -> str:
    to_encode = data.copy()
    expire = datetime.now(timezone.utc) + (
        expires_delta if expires_delta is not None else timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    )
    to_encode.update({"exp": expire})
    encoded_jwt = jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)
    return encoded_jwt


# Get user by email.
def get_user_by_email(db: Session, email: str) -> Optional[User]:
    return db.query(User).filter(User.email == email).first()


# Authenticate user.
def authenticate_user(db: Session, email: str, password: str) -> Optional[User]:
    user = get_user_by_email(db, email)
    if not user:
        return None
    if not verify_password(password, user.hashed_password):
        return None
    return user


# Get current user.
def get_current_user(
    token: str = Depends(oauth2_scheme),
    db: Session = Depends(get_db),
) -> User:
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        email: str | None = payload.get("sub")
        if email is None:
            raise credentials_exception
    except JWTError:
        raise credentials_exception
    user = get_user_by_email(db, email=email)
    if user is None:
        raise credentials_exception
    return user


# Get current admin user.
def get_current_admin_user(current_user: User = Depends(get_current_user)) -> User:
    if current_user.role != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Insufficient permissions",
        )
    return current_user


