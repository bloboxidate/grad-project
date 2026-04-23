"""Baseline schema

Captures the complete schema previously created at runtime by
``db.init_db`` + the ad-hoc ``ALTER TABLE`` calls in ``db.py``. Running this
against an empty DB is equivalent to calling ``init_db`` once.

Revision ID: 0001_baseline
Revises:
Create Date: 2026-04-16

"""
from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op


revision: str = "0001_baseline"
down_revision: Union[str, Sequence[str], None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


# Alembic upgrade for this revision.
def upgrade() -> None:
    # users
    op.create_table(
        "users",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("email", sa.String(), nullable=False),
        sa.Column("hashed_password", sa.String(), nullable=False),
        sa.Column("full_name", sa.String(), nullable=True),
        sa.Column("role", sa.String(), nullable=False, server_default="employee"),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_users_id", "users", ["id"])
    op.create_index("ix_users_email", "users", ["email"], unique=True)

    # policies
    op.create_table(
        "policies",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("title", sa.String(), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("category", sa.String(), nullable=True),
        sa.Column("version", sa.String(), nullable=True),
        sa.Column("file_path", sa.String(), nullable=False),
        sa.Column("file_name", sa.String(), nullable=False),
        sa.Column("owner_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("rag_index_status", sa.String(), nullable=True),
        sa.Column("rag_index_error", sa.Text(), nullable=True),
        sa.Column("rag_chunk_count", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_policies_id", "policies", ["id"])

    # policy_rag_chunks
    op.create_table(
        "policy_rag_chunks",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "policy_id",
            sa.Integer(),
            sa.ForeignKey("policies.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("policy_title", sa.String(), nullable=False),
        sa.Column("policy_filename", sa.String(), nullable=False, server_default=""),
        sa.Column("page_number", sa.Integer(), nullable=True),
        sa.Column("chunk_index", sa.Integer(), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("embedding_json", sa.Text(), nullable=False),
        sa.Column("embed_model", sa.String(), nullable=False, server_default=""),
        sa.Column("section_hint", sa.String(), nullable=True),
    )
    op.create_index("ix_policy_rag_chunks_id", "policy_rag_chunks", ["id"])
    op.create_index("ix_policy_rag_chunks_policy_id", "policy_rag_chunks", ["policy_id"])

    # app_locks
    op.create_table(
        "app_locks",
        sa.Column("lock_name", sa.String(), primary_key=True),
        sa.Column("locked_at", sa.DateTime(), nullable=False),
        sa.Column("worker_id", sa.String(), nullable=True),
    )
    op.create_index("ix_app_locks_lock_name", "app_locks", ["lock_name"])

    # policy_acknowledgements
    op.create_table(
        "policy_acknowledgements",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("policy_id", sa.Integer(), sa.ForeignKey("policies.id"), nullable=False),
        sa.Column("acknowledged_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_policy_acknowledgements_id", "policy_acknowledgements", ["id"])

    # games
    op.create_table(
        "games",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("title", sa.String(), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("points", sa.Integer(), nullable=False, server_default="50"),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_games_id", "games", ["id"])

    # game_completions
    op.create_table(
        "game_completions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("game_id", sa.Integer(), sa.ForeignKey("games.id"), nullable=False),
        sa.Column("completed_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_game_completions_id", "game_completions", ["id"])

    # analyzed_policy_documents
    op.create_table(
        "analyzed_policy_documents",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("document_name", sa.String(), nullable=False),
        sa.Column("file_name", sa.String(), nullable=False),
        sa.Column("frameworks", sa.String(), nullable=True),
        sa.Column("gaps_json", sa.Text(), nullable=True),
        sa.Column("content_text", sa.Text(), nullable=True),
        sa.Column("kind", sa.String(), nullable=False, server_default="frameworks"),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_analyzed_policy_documents_id", "analyzed_policy_documents", ["id"])

    # generated_quizzes
    op.create_table(
        "generated_quizzes",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("title", sa.String(), nullable=False),
        sa.Column("source_type", sa.String(), nullable=False),
        sa.Column(
            "policy_document_id",
            sa.Integer(),
            sa.ForeignKey("analyzed_policy_documents.id"),
            nullable=True,
        ),
        sa.Column("quiz_content", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("created_by_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=True),
    )
    op.create_index("ix_generated_quizzes_id", "generated_quizzes", ["id"])

    # quiz_progress
    op.create_table(
        "quiz_progress",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column(
            "generated_quiz_id",
            sa.Integer(),
            sa.ForeignKey("generated_quizzes.id"),
            nullable=False,
        ),
        sa.Column("current_index", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("points", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_quiz_progress_id", "quiz_progress", ["id"])

    # quiz_attempts
    op.create_table(
        "quiz_attempts",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column(
            "generated_quiz_id",
            sa.Integer(),
            sa.ForeignKey("generated_quizzes.id"),
            nullable=False,
        ),
        sa.Column("score", sa.Integer(), nullable=False),
        sa.Column("completed_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_quiz_attempts_id", "quiz_attempts", ["id"])


# Alembic downgrade for this revision.
def downgrade() -> None:
    op.drop_index("ix_quiz_attempts_id", table_name="quiz_attempts")
    op.drop_table("quiz_attempts")
    op.drop_index("ix_quiz_progress_id", table_name="quiz_progress")
    op.drop_table("quiz_progress")
    op.drop_index("ix_generated_quizzes_id", table_name="generated_quizzes")
    op.drop_table("generated_quizzes")
    op.drop_index("ix_analyzed_policy_documents_id", table_name="analyzed_policy_documents")
    op.drop_table("analyzed_policy_documents")
    op.drop_index("ix_game_completions_id", table_name="game_completions")
    op.drop_table("game_completions")
    op.drop_index("ix_games_id", table_name="games")
    op.drop_table("games")
    op.drop_index("ix_policy_acknowledgements_id", table_name="policy_acknowledgements")
    op.drop_table("policy_acknowledgements")
    op.drop_index("ix_app_locks_lock_name", table_name="app_locks")
    op.drop_table("app_locks")
    op.drop_index("ix_policy_rag_chunks_policy_id", table_name="policy_rag_chunks")
    op.drop_index("ix_policy_rag_chunks_id", table_name="policy_rag_chunks")
    op.drop_table("policy_rag_chunks")
    op.drop_index("ix_policies_id", table_name="policies")
    op.drop_table("policies")
    op.drop_index("ix_users_email", table_name="users")
    op.drop_index("ix_users_id", table_name="users")
    op.drop_table("users")

