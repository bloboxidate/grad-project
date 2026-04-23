import logging
import os
from pathlib import Path
from typing import List, Optional

from fastapi import APIRouter, BackgroundTasks, Depends, File, HTTPException, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from db import SessionLocal, get_db
from config import POLICY_CHAT_RAG_ENABLED
from file_validation import enforce_size_limit, validate_upload
from models import Policy, PolicyAcknowledgement
from policy_chat_rag import (
    PolicyChatIndexResult,
    apply_policy_rag_index_outcome,
    index_policy_for_chat,
)
from schemas import PolicyAcknowledgementRead, PolicyListItem, PolicyRead
from security import get_current_admin_user, get_current_user


_log = logging.getLogger(__name__)

STORAGE_ROOT = Path(os.getenv("POLICY_STORAGE_ROOT", "storage/policies")).resolve()

router = APIRouter(prefix="/api/policies", tags=["policies"])


# Ensure storage root.
def ensure_storage_root() -> None:
    STORAGE_ROOT.mkdir(parents=True, exist_ok=True)


# Async: background index policy rag.
async def _background_index_policy_rag(
    policy_id: int,
    policy_title: str,
    content: bytes,
    file_name: str,
) -> None:
    db = SessionLocal()
    try:
        res = await index_policy_for_chat(db, policy_id, policy_title, content, file_name)
        apply_policy_rag_index_outcome(db, policy_id, res)
    except Exception as e:
        _log.warning("background policy RAG index failed for policy %s: %s", policy_id, e)
        try:
            apply_policy_rag_index_outcome(
                db,
                policy_id,
                PolicyChatIndexResult(ok=False, error=str(e).replace("\n", " ")[:240]),
            )
        except Exception:
            pass
    finally:
        db.close()


# Policy read after rag upload.
def _policy_read_after_rag_upload(read: PolicyRead, rag_enabled: bool) -> PolicyRead:
    if not rag_enabled:
        return read
    return read.model_copy(
        update={
            "rag_status": "indexing_in_background",
            "rag_indexed": None,
            "rag_chunk_count": None,
        }
    )


# Async: upload policy.
@router.post(
    "/upload",
    response_model=PolicyRead,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(get_current_admin_user)],
)
async def upload_policy(
    background_tasks: BackgroundTasks,
    file: UploadFile,
    title: str,
    description: Optional[str] = None,
    category: Optional[str] = None,
    version: Optional[str] = None,
    db: Session = Depends(get_db),
) -> PolicyRead:
    """
    Upload a policy document and store its metadata in the database.

    The file is stored on the local filesystem under storage/policies and,
    if POLICY_CHAT_RAG_ENABLED, chunked and embedded into policy_rag_chunks so
    the normal chatbot (admin and employee) can retrieve it at question time.
    """
    ensure_storage_root()

    validate_upload(file)
    original_name = file.filename or "policy"
    temp_policy = Policy(
        title=title,
        description=description,
        category=category,
        version=version,
        file_path="",
        file_name=original_name,
    )
    db.add(temp_policy)
    db.commit()
    db.refresh(temp_policy)

    policy_dir = STORAGE_ROOT / str(temp_policy.id)
    policy_dir.mkdir(parents=True, exist_ok=True)
    file_path = policy_dir / original_name

    content = await file.read()
    enforce_size_limit(content)
    file_path.write_bytes(content)

    temp_policy.file_path = str(file_path)
    if POLICY_CHAT_RAG_ENABLED:
        temp_policy.rag_index_status = "pending"
        temp_policy.rag_index_error = None
        temp_policy.rag_chunk_count = None
    else:
        temp_policy.rag_index_status = "disabled"
        temp_policy.rag_index_error = None
        temp_policy.rag_chunk_count = 0
    db.add(temp_policy)
    db.commit()
    db.refresh(temp_policy)

    if POLICY_CHAT_RAG_ENABLED:
        background_tasks.add_task(
            _background_index_policy_rag,
            temp_policy.id,
            temp_policy.title,
            content,
            original_name,
        )

    read = PolicyRead.model_validate(temp_policy)
    return _policy_read_after_rag_upload(read, POLICY_CHAT_RAG_ENABLED)


# Async: replace policy file.
@router.put(
    "/{policy_id}/file",
    response_model=PolicyRead,
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(get_current_admin_user)],
)
async def replace_policy_file(
    background_tasks: BackgroundTasks,
    policy_id: int,
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
) -> PolicyRead:
    """
    Replace the policy file on disk and refresh metadata. RAG re-index runs in a background task.
    """
    policy = db.query(Policy).filter(Policy.id == policy_id).first()
    if not policy:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Policy not found")

    ensure_storage_root()
    validate_upload(file)
    original_name = file.filename or policy.file_name
    content = await file.read()
    enforce_size_limit(content)

    policy_dir = STORAGE_ROOT / str(policy_id)
    policy_dir.mkdir(parents=True, exist_ok=True)
    file_path = policy_dir / original_name
    file_path.write_bytes(content)

    policy.file_path = str(file_path)
    policy.file_name = original_name
    if POLICY_CHAT_RAG_ENABLED:
        policy.rag_index_status = "pending"
        policy.rag_index_error = None
        policy.rag_chunk_count = None
    else:
        policy.rag_index_status = "disabled"
        policy.rag_index_error = None
        policy.rag_chunk_count = 0
    db.add(policy)
    db.commit()
    db.refresh(policy)

    if POLICY_CHAT_RAG_ENABLED:
        background_tasks.add_task(
            _background_index_policy_rag,
            policy.id,
            policy.title,
            content,
            original_name,
        )

    read = PolicyRead.model_validate(policy)
    return _policy_read_after_rag_upload(read, POLICY_CHAT_RAG_ENABLED)


# List policies.
@router.get("/", response_model=List[PolicyListItem])
def list_policies(
    category: Optional[str] = None,
    search: Optional[str] = None,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
) -> List[PolicyListItem]:
    """
    List policies with optional category and text search.
    Accessible to both admins and employees.
    """
    query = db.query(Policy)
    if category:
        query = query.filter(Policy.category == category)
    if search:
        like = f"%{search}%"
        query = query.filter(
            (Policy.title.ilike(like)) | (Policy.description.ilike(like))
        )

    policies = query.order_by(Policy.created_at.desc()).all()
    return [PolicyListItem.model_validate(p) for p in policies]


# Get policy.
@router.get("/{policy_id}", response_model=PolicyRead)
def get_policy(
    policy_id: int,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
) -> PolicyRead:
    policy = db.query(Policy).filter(Policy.id == policy_id).first()
    if not policy:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Policy not found")
    return PolicyRead.model_validate(policy)


# Download policy.
@router.get("/{policy_id}/download")
def download_policy(
    policy_id: int,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
) -> FileResponse:
    policy = db.query(Policy).filter(Policy.id == policy_id).first()
    if not policy:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Policy not found")

    file_path = Path(policy.file_path)
    if not file_path.is_file():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Policy file not found on server",
        )

    return FileResponse(
        path=str(file_path),
        filename=policy.file_name,
        media_type="application/octet-stream",
    )


# Acknowledge policy.
@router.post(
    "/{policy_id}/acknowledge",
    response_model=PolicyAcknowledgementRead,
    status_code=status.HTTP_201_CREATED,
)
def acknowledge_policy(
    policy_id: int,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
) -> PolicyAcknowledgementRead:
    policy = db.query(Policy).filter(Policy.id == policy_id).first()
    if not policy:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Policy not found")

    existing = (
        db.query(PolicyAcknowledgement)
        .filter(
            PolicyAcknowledgement.user_id == current_user.id,
            PolicyAcknowledgement.policy_id == policy_id,
        )
        .first()
    )
    if existing:
        return PolicyAcknowledgementRead.model_validate(existing)

    ack = PolicyAcknowledgement(user_id=current_user.id, policy_id=policy_id)
    db.add(ack)
    db.commit()
    db.refresh(ack)
    return PolicyAcknowledgementRead.model_validate(ack)

