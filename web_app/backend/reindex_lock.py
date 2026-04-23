"""
DB-backed lock for admin RAG reindex (works across multiple workers).
"""
from datetime import datetime, timedelta, timezone

from fastapi import HTTPException
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from models import AppLock

LOCK_NAME = "reindex"
STALE = timedelta(minutes=10)


# Acquire reindex lock.
def acquire_reindex_lock(db: Session, worker_id: str, _attempt: int = 0) -> None:
    """Insert or refresh stale lock. Raises HTTP 409 if another worker holds a fresh lock."""
    if _attempt > 10:
        raise HTTPException(status_code=503, detail="Could not acquire reindex lock")
    # Naive UTC datetime to match the AppLock.locked_at column (DateTime without tz).
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    row = db.query(AppLock).filter(AppLock.lock_name == LOCK_NAME).first()
    if row is not None:
        locked_at = row.locked_at or now
        if now - locked_at < STALE:
            raise HTTPException(
                status_code=409,
                detail="Reindex already in progress",
            )
        row.locked_at = now
        row.worker_id = worker_id
        db.commit()
        return

    try:
        db.add(AppLock(lock_name=LOCK_NAME, locked_at=now, worker_id=worker_id))
        db.commit()
    except IntegrityError:
        db.rollback()
        acquire_reindex_lock(db, worker_id, _attempt + 1)


# Release reindex lock.
def release_reindex_lock(db: Session) -> None:
    db.query(AppLock).filter(AppLock.lock_name == LOCK_NAME).delete(synchronize_session=False)
    db.commit()

