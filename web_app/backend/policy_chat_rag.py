"""
RAG store used only by the policy chatbot: chunk + embed uploaded policies, retrieve by question.
Uses LM Studio /v1/embeddings. Sentence-aware chunking; DOCX uses Heading styles for section_hint.
"""
from __future__ import annotations

import asyncio
import io
import json
import logging
import re
from dataclasses import dataclass, field
from typing import Optional

from docx.table import Table
from docx.text.paragraph import Paragraph
from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from config import (
    LM_STUDIO_BASE_URL,
    LM_STUDIO_EMBEDDING_MODEL,
    POLICY_CHAT_RAG_CHUNK_OVERLAP,
    POLICY_CHAT_RAG_CHUNK_SIZE,
    POLICY_CHAT_RAG_DEDUPE_CITATIONS,
    POLICY_CHAT_RAG_EMBED_BATCH,
    POLICY_CHAT_RAG_EMBED_TIMEOUT_SECONDS,
    POLICY_CHAT_RAG_MAX_CONTEXT_CHARS,
    POLICY_CHAT_RAG_MIN_SCORE,
    POLICY_CHAT_RAG_SKIP_MISMATCHED_EMBED_MODEL,
    POLICY_CHAT_RAG_TOP_K,
)
from models import Policy, PolicyRagChunk
from policy_gap import _append_docx_table_lines, _iter_docx_block_items, extract_rag_segments, load_docx_document
from lm_studio_embeddings import _cosine_sim, get_embedding_single, get_embeddings

_log = logging.getLogger(__name__)

# Sentence / line boundaries: Latin . ! ? … Arabic ؟ ۔ CJK 。！？ and newlines
_SENTENCE_SPLIT_RE = re.compile(
    r"(?<=[\.!\?\u061F\u06D4\u2026\u3002\uFF01\uFF1F])\s+|(?<=[。！？])\s*|\n+",
    re.UNICODE,
)


# Split sentence units.
def split_sentence_units(text: str) -> list[str]:
    """Split on sentence punctuation and line breaks; trim empty pieces."""
    if not text or not text.strip():
        return []
    parts = _SENTENCE_SPLIT_RE.split(text.strip())
    return [p.strip() for p in parts if p and p.strip()]


# Flatten document to sentence triples.
def flatten_document_to_sentence_triples(
    file_content: bytes,
    file_name: str,
) -> list[tuple[Optional[int], Optional[str], str]]:
    """
    Flatten document to (page_number, section_hint, sentence) rows.
    section_hint is set for DOCX body sentences from the latest Heading paragraph.
    """
    fn = (file_name or "").lower()
    out: list[tuple[Optional[int], Optional[str], str]] = []

    if fn.endswith(".docx"):
        doc = load_docx_document(io.BytesIO(file_content))
        last_heading: Optional[str] = None
        for block in _iter_docx_block_items(doc):
            if isinstance(block, Paragraph):
                raw = (block.text or "").strip()
                if not raw:
                    continue
                style_name = ""
                try:
                    if block.style and block.style.name:
                        style_name = block.style.name
                except (AttributeError, ValueError, TypeError):
                    pass
                if style_name.startswith("Heading"):
                    last_heading = raw[:120]
                    continue
                for unit in split_sentence_units(raw):
                    out.append((None, last_heading, unit))
            elif isinstance(block, Table):
                table_lines: list[str] = []
                _append_docx_table_lines(block, table_lines)
                for line in table_lines:
                    for unit in split_sentence_units(line):
                        out.append((None, last_heading, unit))
        return out

    segments = extract_rag_segments(file_content, file_name)
    for page, seg_text in segments:
        for unit in split_sentence_units(seg_text):
            out.append((page, None, unit))
    return out


# Next overlap start triples.
def _next_overlap_start_triples(
    sentences: list[tuple[Optional[int], Optional[str], str]],
    end_exclusive: int,
    overlap_chars: int,
) -> int:
    if end_exclusive <= 0 or overlap_chars <= 0:
        return end_exclusive
    total = 0
    j = end_exclusive - 1
    while j >= 0 and total < overlap_chars:
        total += len(sentences[j][2]) + 1
        j -= 1
    return max(0, j + 1)


# Chunk sentence triples.
def chunk_sentence_triples(
    sentences: list[tuple[Optional[int], Optional[str], str]],
    max_chars: int,
    overlap: int,
) -> list[tuple[Optional[int], Optional[str], str]]:
    """
    Pack (page, section_hint, sentence) rows into chunks.
    section_hint for each chunk: first non-null hint among sentences in the chunk, else None.
    """
    if not sentences:
        return []

    chunks: list[tuple[Optional[int], Optional[str], str]] = []
    i = 0
    max_chars = max(200, max_chars)
    overlap = max(0, min(overlap, max_chars - 1))

    while i < len(sentences):
        current: list[tuple[Optional[int], Optional[str], str]] = []
        size = 0
        start_i = i

        while i < len(sentences):
            page, hint, sent = sentences[i]
            need = len(sent) + (1 if current else 0)

            if size + need > max_chars and current:
                break

            if size + need > max_chars and not current:
                for k in range(0, len(sent), max_chars):
                    chunks.append((page, hint, sent[k : k + max_chars]))
                i += 1
                break

            current.append((page, hint, sent))
            size += need
            i += 1

        if current:
            text = " ".join(s for _, _, s in current)
            p0 = current[0][0]
            h0: Optional[str] = None
            for _, h, _ in current:
                if h:
                    h0 = h
                    break
            chunks.append((p0, h0, text))

        if i >= len(sentences):
            break

        ni = _next_overlap_start_triples(sentences, i, overlap)
        if ni <= start_i:
            i = max(ni, start_i + 1)
        else:
            i = ni

    return chunks


# Count legacy policy rag chunks.
def count_legacy_policy_rag_chunks(db: Session) -> int:
    """Rows with NULL or empty embed_model (pre-migration / legacy index)."""
    return (
        db.query(PolicyRagChunk)
        .filter(
            or_(
                PolicyRagChunk.embed_model.is_(None),
                PolicyRagChunk.embed_model == "",
            )
        )
        .count()
    )


# Count total policy rag chunks.
def count_total_policy_rag_chunks(db: Session) -> int:
    return db.query(func.count(PolicyRagChunk.id)).scalar() or 0


# Log legacy chunks warning if any.
def log_legacy_chunks_warning_if_any(db: Session, *, legacy_chunks_found: int | None = None) -> int:
    n = legacy_chunks_found if legacy_chunks_found is not None else count_legacy_policy_rag_chunks(db)
    if n > 0:
        _log.warning(
            "%s policy RAG chunks have no embed_model and will be skipped. "
            "Run /api/admin/reindex-policy-chat-rag to fix.",
            n,
        )
    return n


# Delete chunks for policy.
def delete_chunks_for_policy(db: Session, policy_id: int) -> None:
    db.query(PolicyRagChunk).filter(PolicyRagChunk.policy_id == policy_id).delete(
        synchronize_session=False
    )


@dataclass
class PolicyChatIndexResult:
    ok: bool
    chunk_count: int = 0
    error: Optional[str] = None


# Apply policy rag index outcome.
def apply_policy_rag_index_outcome(db: Session, policy_id: int, result: PolicyChatIndexResult) -> None:
    """Persist RAG index status and chunk count on the policy row."""
    p = db.query(Policy).filter(Policy.id == policy_id).first()
    if not p:
        return
    if result.ok:
        p.rag_index_status = "indexed"
        p.rag_chunk_count = result.chunk_count
        p.rag_index_error = None
    else:
        p.rag_index_status = "failed"
        p.rag_index_error = (result.error or "unknown")[:500]
        p.rag_chunk_count = 0
    db.add(p)
    db.commit()


@dataclass
class PolicyChatCitation:
    policy_id: int
    policy_title: str
    policy_filename: str
    chunk_index: int
    page_number: Optional[int] = None
    similarity_score: float = 0.0
    section_hint: Optional[str] = None
    snippet: str = ""


@dataclass
class PolicyChatRetrieveResult:
    context_text: Optional[str] = None
    citations: list[PolicyChatCitation] = field(default_factory=list)
    no_similarity_match: bool = False


# Snippet preview.
def _snippet_preview(text: str, max_len: int = 150) -> str:
    s = " ".join((text or "").split())
    if len(s) <= max_len:
        return s
    cut = s[:max_len]
    min_keep = max_len // 4
    boundary = -1
    i = len(cut) - 1
    while i > min_keep:
        if cut[i].isspace():
            boundary = i
            break
        i -= 1
    if boundary >= 0:
        return cut[:boundary].rstrip() + "…"
    return cut.rstrip() + "…"


# Docx section hint.
def _docx_section_hint(chunk_text: str, policy_filename: str) -> Optional[str]:
    if not (policy_filename or "").lower().endswith(".docx"):
        return None
    for line in (chunk_text or "").splitlines():
        st = line.strip()
        if len(st) >= 2:
            return st[:120]
    return None


# Stored or fallback section hint.
def _stored_or_fallback_section_hint(r: PolicyRagChunk) -> Optional[str]:
    stored = getattr(r, "section_hint", None)
    if stored and str(stored).strip():
        return str(stored).strip()[:120]
    return _docx_section_hint(r.text or "", r.policy_filename or "")


# Context line for chunk.
def _context_line_for_chunk(r: PolicyRagChunk, policy_description: Optional[str] = None) -> str:
    label_extra = (policy_description or "").strip() or "Policy"
    if r.page_number is not None:
        loc = f"page {r.page_number}"
    else:
        loc = f"chunk {r.chunk_index}"
    return f"[Policy: {r.policy_title} — {label_extra} ({loc})]\n{r.text.strip()}"


# Purpose: Chunk a policy file, embed chunks via LM Studio, and persist PolicyRagChunk rows for chat RAG.
# Used by: routers_policies uploads, main.py background RAG indexing, admin reindex endpoint.
# Flow: flatten → chunk → batched embeddings → replace chunks for policy_id in DB; returns PolicyChatIndexResult.
async def index_policy_for_chat(
    db: Session,
    policy_id: int,
    policy_title: str,
    file_content: bytes,
    file_name: str,
) -> PolicyChatIndexResult:
    embed_model = LM_STUDIO_EMBEDDING_MODEL
    timeout = max(5.0, float(POLICY_CHAT_RAG_EMBED_TIMEOUT_SECONDS))

    triples = flatten_document_to_sentence_triples(file_content, file_name)
    if not triples:
        return PolicyChatIndexResult(
            ok=False,
            error="could not extract text (unsupported or empty document)",
        )

    chunks = chunk_sentence_triples(
        triples,
        max_chars=POLICY_CHAT_RAG_CHUNK_SIZE,
        overlap=POLICY_CHAT_RAG_CHUNK_OVERLAP,
    )
    if not chunks:
        return PolicyChatIndexResult(ok=False, error="no chunks after sentence splitting")

    try:
        texts = [c[2] for c in chunks]
        embeddings: list[list[float]] = []
        batch_size = max(1, POLICY_CHAT_RAG_EMBED_BATCH)
        for b in range(0, len(texts), batch_size):
            batch = texts[b : b + batch_size]
            try:
                embs = await asyncio.wait_for(
                    get_embeddings(batch, LM_STUDIO_BASE_URL, embed_model, timeout=timeout),
                    timeout=timeout + 5.0,
                )
            except asyncio.TimeoutError:
                return PolicyChatIndexResult(ok=False, error="embedding timeout")
            if len(embs) != len(batch):
                return PolicyChatIndexResult(
                    ok=False,
                    error="embedding API returned fewer vectors than chunks",
                )
            embeddings.extend(embs)
    except Exception as e:
        msg = str(e).replace("\n", " ")[:240]
        _log.warning("policy_chat_rag: embedding failed for policy %s: %s", policy_id, e)
        if "timeout" in msg.lower() or isinstance(e, asyncio.TimeoutError):
            return PolicyChatIndexResult(ok=False, error="embedding timeout")
        return PolicyChatIndexResult(ok=False, error=f"embedding failed: {msg}")

    if len(embeddings) != len(chunks):
        return PolicyChatIndexResult(ok=False, error="embedding count mismatch")

    try:
        delete_chunks_for_policy(db, policy_id)
        inserted = 0
        for idx, ((page_num, section_hint, chunk_text), emb) in enumerate(zip(chunks, embeddings)):
            if not emb:
                continue
            row = PolicyRagChunk(
                policy_id=policy_id,
                policy_title=policy_title or file_name,
                policy_filename=file_name or "",
                page_number=page_num,
                chunk_index=idx,
                text=chunk_text,
                embedding_json=json.dumps(emb),
                embed_model=embed_model,
                section_hint=section_hint,
            )
            db.add(row)
            inserted += 1
        db.commit()
    except Exception as e:
        msg = str(e).replace("\n", " ")[:240]
        _log.warning("policy_chat_rag: DB write failed for policy %s: %s", policy_id, e)
        db.rollback()
        return PolicyChatIndexResult(ok=False, error=f"database error: {msg}")

    return PolicyChatIndexResult(ok=True, chunk_count=inserted)


# Purpose: Embed the user question and return top similar chunks + citation metadata for the chat system prompt.
# Used by: main.py _policy_chat_rag_context before LM Studio chat completion.
# Flow: Filter chunks by embed model → query embedding → cosine rank → dedupe/snippet citations → context string.
async def retrieve_policy_chat_rag(db: Session, user_message: str) -> PolicyChatRetrieveResult:
    msg = (user_message or "").strip()
    if not msg:
        return PolicyChatRetrieveResult()

    rows = db.query(PolicyRagChunk).order_by(PolicyRagChunk.policy_id, PolicyRagChunk.chunk_index).all()
    if not rows:
        return PolicyChatRetrieveResult()

    current_model = LM_STUDIO_EMBEDDING_MODEL
    mismatch_models: set[str] = set()
    skipped_legacy = 0
    skipped_mismatch = 0

    filtered_rows: list[PolicyRagChunk] = []
    for r in rows:
        sm = (r.embed_model or "").strip()
        if not sm:
            skipped_legacy += 1
            if POLICY_CHAT_RAG_SKIP_MISMATCHED_EMBED_MODEL:
                continue
        elif sm != current_model:
            mismatch_models.add(sm)
            if POLICY_CHAT_RAG_SKIP_MISMATCHED_EMBED_MODEL:
                skipped_mismatch += 1
                continue
        filtered_rows.append(r)

    if mismatch_models:
        if POLICY_CHAT_RAG_SKIP_MISMATCHED_EMBED_MODEL:
            _log.warning(
                "policy_chat_rag: skipping %s chunks due to embedding model mismatch (stored=%s vs current=%s)",
                skipped_mismatch,
                mismatch_models,
                current_model,
            )
        else:
            _log.warning(
                "policy_chat_rag: embedding model differs (stored=%s vs current=%s); "
                "including mismatched chunks (POLICY_CHAT_RAG_SKIP_MISMATCHED_EMBED_MODEL=0)",
                mismatch_models,
                current_model,
            )
    if skipped_legacy:
        if POLICY_CHAT_RAG_SKIP_MISMATCHED_EMBED_MODEL:
            _log.warning(
                "policy_chat_rag: skipping %s chunks due to missing embed_model (re-index policies to fix)",
                skipped_legacy,
            )
        else:
            _log.warning(
                "policy_chat_rag: %s chunks have no embed_model stored; including them in retrieval "
                "(re-index to record model name)",
                skipped_legacy,
            )

    if not filtered_rows:
        return PolicyChatRetrieveResult()

    timeout = max(5.0, float(POLICY_CHAT_RAG_EMBED_TIMEOUT_SECONDS))
    try:
        query_emb = await asyncio.wait_for(
            get_embedding_single(msg, LM_STUDIO_BASE_URL, current_model, timeout=timeout),
            timeout=timeout + 5.0,
        )
    except (asyncio.TimeoutError, Exception) as e:
        _log.warning("policy_chat_rag: query embedding failed: %s", e)
        return PolicyChatRetrieveResult()

    if not query_emb:
        return PolicyChatRetrieveResult()

    qdim = len(query_emb)
    scored_raw: list[tuple[float, PolicyRagChunk]] = []
    dim_checked = False

    for r in filtered_rows:
        try:
            emb = json.loads(r.embedding_json)
        except (json.JSONDecodeError, TypeError):
            continue
        if not isinstance(emb, list) or not emb:
            continue
        if not dim_checked:
            if len(emb) != qdim:
                _log.error(
                    "policy_chat_rag: embedding dimension mismatch query=%s vs stored=%s; skipping RAG",
                    qdim,
                    len(emb),
                )
                return PolicyChatRetrieveResult()
            dim_checked = True
        elif len(emb) != qdim:
            continue
        scored_raw.append((_cosine_sim(query_emb, emb), r))

    min_score = POLICY_CHAT_RAG_MIN_SCORE
    scored = [(s, r) for s, r in scored_raw if s >= min_score]
    no_similarity_match = bool(scored_raw) and not scored
    if not scored:
        return PolicyChatRetrieveResult(no_similarity_match=no_similarity_match)

    scored.sort(key=lambda x: -x[0])
    if POLICY_CHAT_RAG_DEDUPE_CITATIONS:
        best_by_policy: dict[int, tuple[float, PolicyRagChunk]] = {}
        for s, r in scored:
            prev = best_by_policy.get(r.policy_id)
            if prev is None or s > prev[0]:
                best_by_policy[r.policy_id] = (s, r)
        scored = list(best_by_policy.values())
        scored.sort(key=lambda x: -x[0])

    top_k = max(1, POLICY_CHAT_RAG_TOP_K)
    top = scored[:top_k]
    top.sort(key=lambda t: (t[1].policy_id, t[1].chunk_index))

    policy_ids = {r.policy_id for _, r in top}
    desc_by_policy_id: dict[int, str] = {}
    if policy_ids:
        for pid, desc in (
            db.query(Policy.id, Policy.description)
            .filter(Policy.id.in_(policy_ids))
            .all()
        ):
            desc_by_policy_id[pid] = (desc or "").strip()

    parts: list[str] = []
    citations: list[PolicyChatCitation] = []
    for sim, r in top:
        parts.append(
            _context_line_for_chunk(
                r, policy_description=desc_by_policy_id.get(r.policy_id)
            )
        )
        fn = r.policy_filename or ""
        chunk_body = r.text or ""
        citations.append(
            PolicyChatCitation(
                policy_id=r.policy_id,
                policy_title=r.policy_title,
                policy_filename=fn,
                chunk_index=r.chunk_index,
                page_number=r.page_number,
                similarity_score=round(float(sim), 4),
                section_hint=_stored_or_fallback_section_hint(r),
                snippet=_snippet_preview(chunk_body),
            )
        )

    text = "\n\n---\n\n".join(parts)
    max_chars = max(1000, POLICY_CHAT_RAG_MAX_CONTEXT_CHARS)
    if len(text) > max_chars:
        text = text[: max_chars - 20] + "\n\n[... truncated ...]"

    return PolicyChatRetrieveResult(
        context_text=text,
        citations=citations,
        no_similarity_match=False,
    )

