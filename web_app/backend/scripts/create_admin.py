"""
One-time admin bootstrap script.

Because the public `/api/auth/register` endpoint always creates employees
(to prevent privilege escalation), the very first admin must be seeded
out-of-band using this script.

Usage
-----
From the repo root:

    python backend/scripts/create_admin.py

Or non-interactively:

    python backend/scripts/create_admin.py \
        --email admin@example.com --password 'strongPw!' --name 'Site Admin'

Re-running with the same email will either fail (default) or promote the
existing user to admin and optionally reset their password when
`--update-existing` is passed.
"""
from __future__ import annotations

import argparse
import getpass
import sys
from pathlib import Path

# Make `backend/` importable when this script is run directly.
BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from db import SessionLocal, init_db  # noqa: E402
from models import User  # noqa: E402
from security import get_password_hash  # noqa: E402


# Prompt password.
def _prompt_password() -> str:
    while True:
        pw = getpass.getpass("Password (min 8 chars): ")
        if len(pw) < 8:
            print("  ✗ password must be at least 8 characters", file=sys.stderr)
            continue
        confirm = getpass.getpass("Confirm password:      ")
        if pw != confirm:
            print("  ✗ passwords do not match", file=sys.stderr)
            continue
        return pw


# Main.
def main() -> int:
    parser = argparse.ArgumentParser(description="Create (or promote) an admin user.")
    parser.add_argument("--email", help="Admin email address")
    parser.add_argument("--password", help="Admin password (prompted if omitted)")
    parser.add_argument("--name", help="Full display name", default=None)
    parser.add_argument(
        "--update-existing",
        action="store_true",
        help="If a user with this email already exists, promote them to admin "
        "and reset their password instead of failing.",
    )
    args = parser.parse_args()

    email = (args.email or input("Email: ")).strip().lower()
    if not email or "@" not in email:
        print("error: a valid email is required", file=sys.stderr)
        return 2

    password = args.password or _prompt_password()
    full_name = args.name

    init_db()
    db = SessionLocal()
    try:
        existing = db.query(User).filter(User.email == email).first()
        if existing and not args.update_existing:
            print(
                f"error: user '{email}' already exists. "
                "Re-run with --update-existing to promote/reset.",
                file=sys.stderr,
            )
            return 1

        if existing:
            existing.role = "admin"
            existing.is_active = True
            existing.hashed_password = get_password_hash(password)
            if full_name:
                existing.full_name = full_name
            db.commit()
            db.refresh(existing)
            print(f"✓ updated existing user to admin: {existing.email} (id={existing.id})")
        else:
            user = User(
                email=email,
                full_name=full_name,
                role="admin",
                is_active=True,
                hashed_password=get_password_hash(password),
            )
            db.add(user)
            db.commit()
            db.refresh(user)
            print(f"✓ created admin: {user.email} (id={user.id})")
        return 0
    finally:
        db.close()


if __name__ == "__main__":
    raise SystemExit(main())

