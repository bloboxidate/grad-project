from datetime import datetime
from typing import Optional

from pydantic import BaseModel, ConfigDict, EmailStr, field_validator, model_validator


# ===== Auth Schemas =====


class UserBase(BaseModel):
    email: EmailStr
    full_name: Optional[str] = None
    role: str = "employee"


class UserCreate(UserBase):
    password: str


class UserRead(UserBase):
    id: int
    is_active: bool
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"


class TokenData(BaseModel):
    email: Optional[EmailStr] = None


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class LoginRequiresOtpResponse(BaseModel):
    """Returned when admin login requires OTP step."""
    requires_otp: bool = True
    session_id: str


class VerifyAdminOtpRequest(BaseModel):
    session_id: str
    otp: str


# ===== Policy Schemas (basic, can be expanded later) =====


class PolicyBase(BaseModel):
    title: str
    description: Optional[str] = None
    category: Optional[str] = None
    version: Optional[str] = None


class PolicyRead(PolicyBase):
    id: int
    file_name: str
    created_at: datetime
    updated_at: datetime
    rag_index_status: Optional[str] = None
    rag_index_error: Optional[str] = None
    rag_chunk_count: Optional[int] = None
    # Derived / legacy presentation fields
    rag_indexed: Optional[bool] = None
    rag_error: Optional[str] = None
    # e.g. "indexing_in_background" when RAG indexing runs after the HTTP response returns.
    rag_status: Optional[str] = None

    # Sync rag fields.
    @model_validator(mode="after")
    def _sync_rag_fields(self) -> "PolicyRead":
        updates: dict = {}
        if self.rag_index_error and self.rag_error is None:
            updates["rag_error"] = self.rag_index_error
        if self.rag_index_status == "indexed" and self.rag_indexed is None:
            updates["rag_indexed"] = True
        elif self.rag_index_status in ("failed", "disabled") and self.rag_indexed is None:
            updates["rag_indexed"] = False
        if updates:
            return self.model_copy(update=updates)
        return self

    class Config:
        from_attributes = True


class PolicyListItem(PolicyRead):
    pass


class PolicyAcknowledgementRead(BaseModel):
    id: int
    user_id: int
    policy_id: int
    acknowledged_at: datetime

    class Config:
        from_attributes = True


# ===== Gamification Schemas =====


class GameBase(BaseModel):
    title: str
    description: Optional[str] = None
    points: int = 50


class GameCreate(GameBase):
    """Schema for creating a new game. Title required, points >= 0."""
    points: int = 50

    # Title not empty.
    @field_validator("title")
    @classmethod
    def title_not_empty(cls, v: str) -> str:
        if not (v and v.strip()):
            raise ValueError("Title is required")
        return v.strip()

    # Points non negative.
    @field_validator("points")
    @classmethod
    def points_non_negative(cls, v: int) -> int:
        if v < 0:
            raise ValueError("Points must be >= 0")
        return v


class GameUpdate(BaseModel):
    """Schema for updating a game. All fields optional."""
    title: Optional[str] = None
    description: Optional[str] = None
    points: Optional[int] = None
    is_active: Optional[bool] = None

    # Title not empty.
    @field_validator("title")
    @classmethod
    def title_not_empty(cls, v: Optional[str]) -> Optional[str]:
        if v is not None and not v.strip():
            raise ValueError("Title cannot be empty")
        return v.strip() if v else None

    # Points non negative.
    @field_validator("points")
    @classmethod
    def points_non_negative(cls, v: Optional[int]) -> Optional[int]:
        if v is not None and v < 0:
            raise ValueError("Points must be >= 0")
        return v


class GameRead(GameBase):
    id: int
    is_active: bool
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


class GameReadWithCompletion(GameRead):
    """Game with completed flag for current user (used by GET /games)."""
    completed: bool = False


class GameCompletionRead(BaseModel):
    id: int
    game_id: int
    user_id: int
    completed_at: datetime

    class Config:
        from_attributes = True


class LeaderboardEntry(BaseModel):
    user_id: int
    email: EmailStr
    full_name: Optional[str] = None
    total_points: int


# ===== Analyzed Policy Documents (Gap Analysis) =====


class AnalyzedPolicyDocumentRead(BaseModel):
    """Full record for admin: includes gaps."""

    id: int
    document_name: str
    file_name: str
    frameworks: Optional[str] = None
    gaps: list  # list of gap dicts
    created_at: datetime

    class Config:
        from_attributes = True


class AnalyzedPolicyDocumentPublic(BaseModel):
    """Public record for employees: no gaps."""

    id: int
    document_name: str
    file_name: str
    created_at: datetime

    class Config:
        from_attributes = True


# ===== LLM routing (optional; default "local" preserves legacy behavior) =====


class ChatRequest(BaseModel):
    model_config = ConfigDict(protected_namespaces=(), populate_by_name=True)

    message: str
    model: str
    context: Optional[str] = None
    model_choice: Optional[str] = "local"
    # Optional local-model override; only used when model_choice == "local".
    # Accepts "primary" / "default" / "" (use LM_STUDIO_MODEL),
    # "validation" / "validator" (use LM_STUDIO_GAP_VALIDATION_MODEL),
    # or an explicit LM Studio model slug.
    local_model: Optional[str] = None


class ReanalyzeRequest(BaseModel):
    model_config = ConfigDict(protected_namespaces=(), populate_by_name=True)

    document_id: int
    frameworks: list[str]
    model_choice: Optional[str] = "local"
    # None = use server default (POLICY_GAP_DUAL_VALIDATION_ENABLED). False = skip second local model pass.
    dual_validation: Optional[bool] = None
    # Optional local-model override used only when model_choice == "local" and dual_validation is False.
    # Accepts "primary" / "default" / "" (use LM_STUDIO_MODEL), "validation" / "validator"
    # (use LM_STUDIO_GAP_VALIDATION_MODEL), or an explicit LM Studio model slug.
    local_model: Optional[str] = None


class EgyptianLegalFromExistingRequest(BaseModel):
    """Run the Egyptian legal analyzer on a document that is already stored (either a
    framework-analyzed document or any prior analyzed row). If an Egyptian-legal result
    already exists for the same file_name + document_name, that row is updated in place."""
    model_config = ConfigDict(protected_namespaces=(), populate_by_name=True)

    source_document_id: int
    model_choice: Optional[str] = "local"
    dual_validation: Optional[bool] = None
    local_model: Optional[str] = None


class EgyptianLegalReanalyzeRequest(BaseModel):
    """Re-run the Egyptian legal analyzer on an existing Egyptian-legal result (in place)."""
    model_config = ConfigDict(protected_namespaces=(), populate_by_name=True)

    document_id: int
    model_choice: Optional[str] = "local"
    dual_validation: Optional[bool] = None
    local_model: Optional[str] = None


class QuizGenerateRequest(BaseModel):
    model_config = ConfigDict(protected_namespaces=(), populate_by_name=True)

    type: str  # "policy" | "cybersecurity_awareness"
    policy_document_id: Optional[int] = None
    prompt: Optional[str] = None
    system_prompt: Optional[str] = None
    model_choice: Optional[str] = "local"


