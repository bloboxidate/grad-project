from datetime import datetime, timezone

from sqlalchemy import Boolean, Column, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import relationship

from db import Base


# Utcnow.
def _utcnow() -> datetime:
    """
    Timezone-aware UTC now, stripped to naive for compatibility with the existing
    ``DateTime`` columns (which were declared without ``timezone=True``).
    Replaces the deprecated ``datetime.utcnow`` callable used as the default.
    """
    return datetime.now(timezone.utc).replace(tzinfo=None)


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    email = Column(String, unique=True, index=True, nullable=False)
    hashed_password = Column(String, nullable=False)
    full_name = Column(String, nullable=True)
    role = Column(String, nullable=False, default="employee")  # "admin" or "employee"
    is_active = Column(Boolean, default=True, nullable=False)
    created_at = Column(DateTime, default=_utcnow, nullable=False)
    updated_at = Column(
        DateTime, default=_utcnow, onupdate=_utcnow, nullable=False
    )

    # Relationships
    policies = relationship("Policy", back_populates="owner", cascade="all,delete")
    acknowledgements = relationship(
        "PolicyAcknowledgement", back_populates="user", cascade="all,delete"
    )
    game_completions = relationship(
        "GameCompletion", back_populates="user", cascade="all,delete"
    )
    quiz_attempts = relationship(
        "QuizAttempt", back_populates="user", cascade="all,delete"
    )
    quiz_progress = relationship(
        "QuizProgress", back_populates="user", cascade="all,delete"
    )


class Policy(Base):
    __tablename__ = "policies"

    id = Column(Integer, primary_key=True, index=True)
    title = Column(String, nullable=False)
    description = Column(Text, nullable=True)
    category = Column(String, nullable=True)
    version = Column(String, nullable=True)

    file_path = Column(String, nullable=False)
    file_name = Column(String, nullable=False)

    owner_id = Column(Integer, ForeignKey("users.id"), nullable=True)

    # Policy chat RAG index state (persisted; survives restarts).
    rag_index_status = Column(String, nullable=True)  # pending | indexed | failed | disabled
    rag_index_error = Column(Text, nullable=True)
    rag_chunk_count = Column(Integer, nullable=True)

    created_at = Column(DateTime, default=_utcnow, nullable=False)
    updated_at = Column(
        DateTime, default=_utcnow, onupdate=_utcnow, nullable=False
    )

    # Relationships
    owner = relationship("User", back_populates="policies")
    acknowledgements = relationship(
        "PolicyAcknowledgement", back_populates="policy", cascade="all,delete"
    )
    rag_chunks = relationship(
        "PolicyRagChunk", back_populates="policy", cascade="all, delete-orphan"
    )


class PolicyRagChunk(Base):
    """
    Vector-RAG chunks for the policy chatbot only: embedded excerpts from uploaded policies.
    Not used for gap analysis; employees get answers grounded in these chunks via /api/chat.
    """

    __tablename__ = "policy_rag_chunks"

    id = Column(Integer, primary_key=True, index=True)
    policy_id = Column(Integer, ForeignKey("policies.id", ondelete="CASCADE"), nullable=False, index=True)
    policy_title = Column(String, nullable=False)
    policy_filename = Column(String, nullable=False, default="")
    page_number = Column(Integer, nullable=True)
    chunk_index = Column(Integer, nullable=False)
    text = Column(Text, nullable=False)
    embedding_json = Column(Text, nullable=False)
    embed_model = Column(String, nullable=False, default="")
    section_hint = Column(String, nullable=True)

    policy = relationship("Policy", back_populates="rag_chunks")


class AppLock(Base):
    """Cross-process locks (e.g. RAG reindex)."""

    __tablename__ = "app_locks"

    lock_name = Column(String, primary_key=True, index=True)
    locked_at = Column(DateTime, nullable=False)
    worker_id = Column(String, nullable=True)


class PolicyAcknowledgement(Base):
    __tablename__ = "policy_acknowledgements"

    id = Column(Integer, primary_key=True, index=True)

    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    policy_id = Column(Integer, ForeignKey("policies.id"), nullable=False)

    acknowledged_at = Column(
        DateTime, default=_utcnow, nullable=False
    )

    # Relationships
    user = relationship("User", back_populates="acknowledgements")
    policy = relationship("Policy", back_populates="acknowledgements")


class Game(Base):
    """
    Simple gamified activity that employees can complete to earn points.
    """

    __tablename__ = "games"

    id = Column(Integer, primary_key=True, index=True)
    title = Column(String, nullable=False)
    description = Column(Text, nullable=True)
    points = Column(Integer, nullable=False, default=50)
    is_active = Column(Boolean, nullable=False, default=True)

    created_at = Column(DateTime, default=_utcnow, nullable=False)
    updated_at = Column(
        DateTime, default=_utcnow, onupdate=_utcnow, nullable=False
    )

    completions = relationship(
        "GameCompletion", back_populates="game", cascade="all,delete"
    )


class GameCompletion(Base):
    """
    Records when a user completes a game/activity.
    """

    __tablename__ = "game_completions"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    game_id = Column(Integer, ForeignKey("games.id"), nullable=False)
    completed_at = Column(DateTime, default=_utcnow, nullable=False)

    user = relationship("User", back_populates="game_completions")
    game = relationship("Game", back_populates="completions")


class AnalyzedPolicyDocument(Base):
    """
    Persisted policy document with gap analysis results.
    Admins see full record including gaps; employees see only document metadata.
    content_text stores extracted text for view/download (PDF/DOCX/TXT at analysis time).
    """

    __tablename__ = "analyzed_policy_documents"

    id = Column(Integer, primary_key=True, index=True)
    document_name = Column(String, nullable=False)  # display title (e.g. file name)
    file_name = Column(String, nullable=False)
    frameworks = Column(String, nullable=True)  # comma-separated
    gaps_json = Column(Text, nullable=True)  # JSON array of gap objects
    content_text = Column(Text, nullable=True)  # extracted text for view/download
    # Which analyzer produced this row: "frameworks" (PCI/ISO/NIST/SOC2) or "egyptian_legal".
    # Kept separate so each page only lists its own analyses.
    kind = Column(String, nullable=False, default="frameworks")
    created_at = Column(DateTime, default=_utcnow, nullable=False)


class GeneratedQuiz(Base):
    """
    Quizzes generated by admins (from a policy document or cybersecurity awareness).
    quiz_content stores JSON: { "questions": [ { "question", "options", "correct_index" } ] } or raw text.
    """

    __tablename__ = "generated_quizzes"

    id = Column(Integer, primary_key=True, index=True)
    title = Column(String, nullable=False)  # e.g. "Policy: X" or "Cybersecurity awareness"
    source_type = Column(String, nullable=False)  # "policy" | "cybersecurity_awareness"
    policy_document_id = Column(Integer, ForeignKey("analyzed_policy_documents.id"), nullable=True)
    quiz_content = Column(Text, nullable=False)
    created_at = Column(DateTime, default=_utcnow, nullable=False)
    created_by_id = Column(Integer, ForeignKey("users.id"), nullable=True)

    attempts = relationship("QuizAttempt", back_populates="quiz", cascade="all,delete")
    progress = relationship("QuizProgress", back_populates="quiz", cascade="all,delete")


class QuizProgress(Base):
    """In-progress quiz state per user (so they can resume after closing). One row per user per quiz."""

    __tablename__ = "quiz_progress"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    generated_quiz_id = Column(Integer, ForeignKey("generated_quizzes.id"), nullable=False)
    current_index = Column(Integer, nullable=False, default=0)  # next question to show (0-based)
    points = Column(Integer, nullable=False, default=0)
    updated_at = Column(DateTime, default=_utcnow, onupdate=_utcnow, nullable=False)

    user = relationship("User", back_populates="quiz_progress")
    quiz = relationship("GeneratedQuiz", back_populates="progress")


class QuizAttempt(Base):
    """Record of a user completing a quiz and their score (0-100). Used for quiz leaderboard."""

    __tablename__ = "quiz_attempts"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    generated_quiz_id = Column(Integer, ForeignKey("generated_quizzes.id"), nullable=False)
    score = Column(Integer, nullable=False)  # 0-100 (10 points per correct answer)
    completed_at = Column(DateTime, default=_utcnow, nullable=False)

    user = relationship("User", back_populates="quiz_attempts")
    quiz = relationship("GeneratedQuiz", back_populates="attempts")


