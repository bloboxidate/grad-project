"""
LM Studio embedding helpers.

Thin wrappers around LM Studio's OpenAI-compatible POST /v1/embeddings used by
the policy chatbot's vector RAG (see policy_chat_rag.py). Policy gap analysis
and Egyptian-legal analysis send the **full extracted document** directly to
LM Studio and do NOT use embeddings/RAG.
"""
import math

import httpx


# Norm.
def _norm(v: list[float]) -> float:
    return math.sqrt(sum(x * x for x in v)) or 1e-10


# Cosine sim.
def _cosine_sim(a: list[float], b: list[float]) -> float:
    if len(a) != len(b) or not a:
        return 0.0
    dot = sum(x * y for x, y in zip(a, b))
    return dot / (_norm(a) * _norm(b))


# Async: get embeddings.
async def get_embeddings(
    texts: list[str],
    base_url: str,
    model: str,
    timeout: float = 60.0,
) -> list[list[float]]:
    """
    Call LM Studio OpenAI-compatible POST /v1/embeddings.
    `input` can be a list of strings; returns one embedding per item.
    """
    url = f"{base_url.rstrip('/')}/v1/embeddings"
    payload = {"model": model, "input": [t.replace("\n", " ").strip() or " " for t in texts]}
    async with httpx.AsyncClient(timeout=timeout) as client:
        resp = await client.post(url, json=payload, headers={"Content-Type": "application/json"})
        resp.raise_for_status()
        data = resp.json()
    out: list[list[float]] = []
    for item in data.get("data", []):
        emb = item.get("embedding")
        if isinstance(emb, list):
            out.append(emb)
        else:
            out.append([])
    return out


# Async: get embedding single.
async def get_embedding_single(
    text: str,
    base_url: str,
    model: str,
    timeout: float = 30.0,
) -> list[float]:
    """Embed a single string."""
    embs = await get_embeddings([text], base_url, model, timeout)
    return embs[0] if embs else []

