"""
Policy gap analysis: extract text from uploaded documents and ask the AI
to compare against selected frameworks, then return structured gap results.
"""
import io
import json
import logging
import os
import re
from typing import Any, Optional

_LOG = logging.getLogger(__name__)

from pypdf import PdfReader
from docx import Document as load_docx_document
from docx.document import Document as DocxDocumentRoot
from docx.oxml.table import CT_Tbl
from docx.oxml.text.paragraph import CT_P
from docx.table import Table, _Cell
from docx.text.paragraph import Paragraph

from prompt_blocks import (
    compliant_checklist_block,
    planned_future_rule_block,
    severity_guidance_block,
    truncation_guidance_block,
)

# Max characters of document text included in the prompt (document body only; system + instructions add more).
# Chatbot sends up to 30k chars for attachments and full text when pasted; use a high default so gap analysis sees the full doc.
# Set env POLICY_GAP_MAX_DOC_CHARS to override (e.g. 80000 for long policies, or 120000 for large-context models).
MAX_DOCUMENT_CHARS = int(os.getenv("POLICY_GAP_MAX_DOC_CHARS", "80000"))

# Send framework names as-is to the model (e.g. "SOC 2" stays "SOC 2").
FRAMEWORK_PROMPT_ALIASES: dict[str, str] = {}


# Normalize extracted text.
def _normalize_extracted_text(text: str) -> str:
    """Strip and normalize extracted document text for consistent prompting."""
    if not text or not isinstance(text, str):
        return ""
    # Remove null bytes and other control characters that can break JSON/display
    text = "".join(c for c in text if c != "\x00" and (ord(c) >= 32 or c in "\n\t\r"))
    # Normalize line endings to \n
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    # Collapse 3+ newlines to at most 2 (keep paragraph breaks, drop excessive blank lines)
    text = re.sub(r"\n{3,}", "\n\n", text)
    # Collapse multiple spaces/tabs within a line to single space (PDFs often have uneven spacing)
    text = re.sub(r"[ \t]+", " ", text)
    # Strip each line of leading/trailing spaces and then strip the whole text
    lines = [line.strip() for line in text.splitlines()]
    text = "\n".join(lines).strip()
    return text


# Framework for prompt.
def _framework_for_prompt(name: str) -> str:
    """Return the name to send in the prompt (no aliasing; use display name as-is)."""
    return FRAMEWORK_PROMPT_ALIASES.get(name, name)


# Iter docx block items.
def _iter_docx_block_items(parent: DocxDocumentRoot | _Cell):
    """Yield Paragraph and Table blocks in document order (body or cell)."""
    if isinstance(parent, DocxDocumentRoot):
        parent_elm = parent.element.body
    else:
        parent_elm = parent._tc
    for child in parent_elm.iterchildren():
        if isinstance(child, CT_P):
            yield Paragraph(child, parent)
        elif isinstance(child, CT_Tbl):
            yield Table(child, parent)


# Append docx table lines.
def _append_docx_table_lines(tbl: Table, out: list[str]) -> None:
    """Flatten a table to one line per row (cells joined with |)."""
    for row in tbl.rows:
        cells: list[str] = []
        for cell in row.cells:
            t = " ".join(cell.text.split())
            if t:
                cells.append(t)
        if cells:
            out.append(" | ".join(cells))


# Extract docx body text.
def _extract_docx_body_text(doc: DocxDocumentRoot) -> str:
    """Body text in reading order: paragraphs and tables (not headers/footers)."""
    out: list[str] = []
    for block in _iter_docx_block_items(doc):
        if isinstance(block, Paragraph):
            t = block.text.strip()
            if t:
                out.append(t)
        else:
            _append_docx_table_lines(block, out)
    return "\n".join(out)


# Extract docx header footer text.
def _extract_docx_header_footer_text(doc: DocxDocumentRoot) -> str:
    """Default header/footer paragraphs and tables (e.g. version, classification)."""
    out: list[str] = []
    for section in doc.sections:
        for part in (section.header, section.footer):
            try:
                for p in part.paragraphs:
                    if p.text.strip():
                        out.append(p.text.strip())
                for tbl in part.tables:
                    _append_docx_table_lines(tbl, out)
            except Exception:
                continue
    return "\n".join(out)


# Extract text from content.
def extract_text_from_content(content: bytes, filename: str) -> str:
    """Extract plain text from PDF, DOCX, or TXT content. Result is normalized (whitespace, line endings, control chars)."""
    filename = (filename or "").lower()
    try:
        raw = ""
        if filename.endswith(".pdf"):
            reader = PdfReader(io.BytesIO(content))
            parts = []
            for page in reader.pages:
                try:
                    parts.append(page.extract_text() or "")
                except Exception:
                    parts.append("")
            raw = "\n".join(parts).strip() or "(No text extracted from PDF)"
        elif filename.endswith(".docx"):
            doc = load_docx_document(io.BytesIO(content))
            body = _extract_docx_body_text(doc)
            hf = _extract_docx_header_footer_text(doc)
            if hf.strip() and body.strip():
                raw = f"{hf.strip()}\n\n{body.strip()}"
            elif body.strip():
                raw = body.strip()
            elif hf.strip():
                raw = hf.strip()
            else:
                raw = "(No text in document)"
        elif filename.endswith(".txt") or filename.endswith(".text"):
            raw = content.decode("utf-8", errors="replace").strip()
        else:
            raw = content.decode("utf-8", errors="replace").strip()
        # Normalize so spacing and control chars don't break prompts or parsing
        return _normalize_extracted_text(raw) if raw and not raw.startswith("(Error") and not raw.startswith("(No ") else raw
    except Exception as e:
        return f"(Error extracting text: {e})"


# Extract rag segments.
def extract_rag_segments(
    content: bytes, filename: str
) -> list[tuple[Optional[int], str]]:
    """
    Extract text as (page_number, text) segments for policy chat RAG.
    PDFs yield one segment per page (1-based page numbers). DOCX/TXT use page None.
    Text is normalized per segment. On failure returns [].
    """
    filename_lower = (filename or "").lower()
    try:
        if filename_lower.endswith(".pdf"):
            reader = PdfReader(io.BytesIO(content))
            out: list[tuple[Optional[int], str]] = []
            for i, page in enumerate(reader.pages):
                try:
                    raw = page.extract_text() or ""
                except Exception:
                    raw = ""
                normalized = _normalize_extracted_text(raw) if raw.strip() else ""
                if normalized and not normalized.startswith("(No "):
                    out.append((i + 1, normalized))
            return out
        full = extract_text_from_content(content, filename)
        if not full or full.startswith("(Error") or full.startswith("(No "):
            return []
        return [(None, full)]
    except Exception:
        return []


# Truncate for prompt.
def _truncate_for_prompt(text: str, max_chars: int) -> str:
    """Truncate text to max_chars, ideally at a word boundary. Append truncation notice if cut."""
    if not text or len(text) <= max_chars:
        return text
    cut = text[: max_chars + 1]
    last_space = cut.rfind(" ")
    if last_space > max_chars // 2:
        cut = cut[:last_space]
    else:
        cut = text[:max_chars]
    return cut.rstrip() + "\n\n[Document truncated for length.]"


# Gap common meta.
def _gap_common_meta(frameworks: list[str], document_name: str | None) -> dict[str, Any]:
    """Shared ordering, counts, and response_prefix for primary and validation gap prompts."""
    raw_frameworks = frameworks or ["PCI DSS"]
    fw_names = [_framework_for_prompt(f) for f in raw_frameworks]
    ordered_frameworks = [fw for fw in FRAMEWORK_ORDER if fw in fw_names]
    frameworks_str = ", ".join(ordered_frameworks)
    requirements_list: list[str] = []
    per_framework_counts: list[str] = []
    for fw in ordered_frameworks:
        ids = FRAMEWORK_REQUIREMENT_IDS.get(fw, [])
        n = len(ids)
        if n:
            requirements_list.extend(ids)
            per_framework_counts.append(f"{fw}: {n} requirements")
    requirements_count = len(requirements_list)
    requirements_text = ", ".join(requirements_list)
    count_breakdown = "; ".join(per_framework_counts) + f". TOTAL: {requirements_count} objects."
    first_id = requirements_list[0] if requirements_list else ""
    last_id = requirements_list[-1] if requirements_list else ""
    order_instruction = (
        f'Output in this exact order from first to last. The FIRST object must be for "{first_id}". '
        f'The LAST object must be for "{last_id}". Do NOT start with a different requirement or framework; follow the list order strictly.'
    )
    policy_instruction = (
        f'In EVERY object set "policy" to exactly: "{document_name}" (the document being assessed). '
        if document_name
        else 'In EVERY object set "policy" to the document or policy name being assessed (e.g. from the document title or filename). '
    )
    policy_val = (document_name or "Policy").replace("\\", "\\\\").replace('"', '\\"')
    # first_id is always the first requirement of ordered_frameworks[0] (requirements_list is built in that order).
    # Do NOT use first_id.split(" ", 1)[0] — that yields "ISO" for "ISO 27001 A.5.1" and breaks the JSON seed.
    first_framework = ordered_frameworks[0] if ordered_frameworks else "PCI DSS"
    first_req_escaped = first_id.replace("\\", "\\\\").replace('"', '\\"')
    response_prefix = f'[ {{"policy": "{policy_val}", "framework": "{first_framework}", "requirement": "{first_req_escaped}", "status": "'
    policy_line = (
        f'Policy name to use in every "policy" field: {document_name}' if document_name else 'Use the document title or filename as the "policy" value in every object.'
    )
    return {
        "ordered_frameworks": ordered_frameworks,
        "frameworks_str": frameworks_str,
        "requirements_list": requirements_list,
        "requirements_text": requirements_text,
        "count_breakdown": count_breakdown,
        "requirements_count": requirements_count,
        "first_id": first_id,
        "last_id": last_id,
        "first_framework": first_framework,
        "order_instruction": order_instruction,
        "response_prefix": response_prefix,
        "policy_instruction": policy_instruction,
        "policy_line": policy_line,
    }


# Is small model.
def is_small_model(model_id: str | None) -> bool:
    """Returns True for any local 8B or smaller model (keyword match on model id)."""
    if not model_id or not str(model_id).strip():
        return False
    mid = str(model_id)
    small_keywords = ("8b", "8B", "foundation-sec", "Foundation-Sec", "small", "mini")
    return any(k in mid for k in small_keywords)


SYSTEM_PROMPT_GAP_SMALL = """You are PoliSync's GRC auditor. Given a policy excerpt and a target framework, return a strict JSON gap analysis. Every requirement must include id, title, description, status (Compliant|Partial|Gap), severity (Low|Medium|High|Critical), the gap (empty string if Compliant), and remediation guidance. Output JSON only - no prose, no markdown fences."""


# Recommendations guidance large block.
def _recommendations_guidance_large_block() -> str:
    """RECOMMENDATIONS section for 70B / cloud / ngrok (replaces generic recommendations_guidance_block)."""
    return """RECOMMENDATIONS:
  - recommendations: ONE sentence, maximum 30 words, starting with a verb (Add/Document/Update/Define/Require/Remove). No lists, no newlines, no pasted policy text.
  - Empty string is acceptable only when status is Compliant. For Partial or Gap the field must not be empty.
  - Do not re-list missingControls here — recommendations explain HOW to close them."""


# Build gap system prompt large.
def _build_gap_system_prompt_large(
    *,
    policy_instruction: str,
    frameworks_str: str,
    first_id: str,
    first_framework: str,
    requirements_count: int,
    count_breakdown: str,
    requirements_text: str,
    last_id: str,
    order_instruction: str,
) -> str:
    return f"""You are a compliance assessor. Your reply must be ONLY a JSON array — no explanation, no "The task is...", no other text.
Format: exactly one array [ {{"policy":"...","framework":"...","requirement":"...","description":"...","status":"...","severity":"...","missingControls":["...one string per gap..."],"recommendations":""}}, ... ] — each item is one object in curly braces {{ }}, comma-separated; do not output multiple separate arrays like ] [ .

=== HOW TO CLASSIFY EACH REQUIREMENT (decide status from the document; do not default to Compliant) ===

{compliant_checklist_block("requirement")}

PARTIAL — Use when:
  - The document partly addresses the requirement but something is missing, OR
  - The document says the control is planned / under review / in development / to be formalized / next quarter / will be / being phased out, OR
  - You have only a paraphrase or reference (e.g. "Section 2 states...") with no concrete implementation detail.
  You MUST set missingControls to at least one concrete item that is missing or not yet in place. Never leave missingControls empty when status is Partial.

GAP — Use when:
  - There is no relevant coverage in the document for this requirement, OR
  - The document does not address the requirement.
  You MUST set missingControls to at least one concrete item. Never leave missingControls empty when status is Gap.

{planned_future_rule_block()}

{severity_guidance_block()}

{_recommendations_guidance_large_block()}

{truncation_guidance_block()}

DEFAULT: When in doubt → Partial or Gap. Most requirements will be Partial or Gap unless the document clearly proves full implementation. Do NOT default to Compliant.

=== OUTPUT FORMAT ===
- Reply = one JSON array: [ {{ object1 }}, {{ object2 }}, ... ]. Each element is an object with CURLY BRACES {{ }} (not square brackets).
- WRONG: [ "status": "Compliant" ]. RIGHT (Compliant): {{ "policy": "...", "framework": "...", "requirement": "...", "description": "...", "status": "Compliant", "severity": "Medium", "missingControls": [], "recommendations": "" }}
- RIGHT (Partial): {{ "policy": "...", "framework": "...", "requirement": "...", "description": "...", "status": "Partial", "severity": "Medium", "missingControls": ["The document does not define roles and responsibilities for this control."], "recommendations": "Define and document roles and responsibilities for this control in the policy." }}
- RIGHT (Gap): {{ "policy": "...", "framework": "...", "requirement": "...", "description": "...", "status": "Gap", "severity": "High", "missingControls": ["No coverage of this requirement was found in the document."], "recommendations": "Add a dedicated section addressing this requirement and assign an owner." }}
- Every object MUST have all eight keys: policy, framework, requirement, description, status, severity, missingControls, recommendations. "policy": {policy_instruction} "framework": must be the full framework name exactly as listed: one of {frameworks_str} (never a single word like "ISO" alone). "requirement": exact ID from the list for that position (e.g. "{first_id}" for object 1).
- "description": one sentence, maximum 20 words, describing what this control requires an organisation to do. Written from the framework perspective. Must not reference the document being assessed.

=== OUTPUT HYGIENE (critical for valid JSON) ===
- Never put inside any field: the words "Correct row", "Document excerpt", "Requirement:", tutorial text, nested JSON, escaped braces, or any sentence from this system prompt.
- Never output placeholder or meta tokens in any field (e.g. substrings like WC-PLH, Synthetic-Example, DOCUMENT_QUOTE, or the words "fictional" / "placeholder"). Those are not from the customer's document.

=== FIELD LENGTH (breaking these rules overflows the LM server — obey strictly) ===
- "recommendations": HARD LIMIT 260 characters maximum. Exactly ONE sentence in YOUR OWN WORDS as the assessor. No "(a)/(b)/(c)" lists; no bullet lists; no multiple paragraphs; NEVER repeat wording.
- NEVER repeat the same sentence or the same two-sentence pattern in "recommendations" (repeating until the output hits the token limit breaks the JSON and fails the whole run). Write the thought once, then close the string.
- NEVER paste long policy text, headings (e.g. "1.2 Scope", "2. Regulatory"), KPI tables, pipe tables (| col |), or numbered sections from the DOCUMENT into "recommendations".

=== PER-REQUIREMENT CONTENT (each array element is independent) ===
- For each object, read that row's "requirement" ID and assess ONLY whether the DOCUMENT addresses that specific topic. Do not answer a different requirement than the one in that row.
- "missingControls": each entry is plain language describing what is missing or weak in the DOCUMENT for THIS requirement (e.g. "Roles and responsibilities for asset inventory are not defined"). Do NOT fill this with bare unrelated control codes like "A.6.3" or "A.5.23" unless that exact text appears in the DOCUMENT. Do NOT reuse one identical missingControls list for many different requirement IDs unless the document truly has the same single gap for each (almost never).
- "recommendations": one sentence under 260 characters, specific to THIS requirement's gap. Do NOT paste the same recommendation string for multiple different requirement IDs (that is invalid). If two requirements differ, the recommended fix must differ or clearly state what is different.

=== JSON OBJECT SHAPE (no sample strings — do not invent content) ===
Each object must include all keys in this order after "requirement": "description", "status", "severity", "missingControls", "recommendations". Use "description": "<one sentence, max 20 words, what the control requires>". Row 1 uses requirement "{first_id}" and framework "{first_framework}".

=== SCOPE ===
- Frameworks: {frameworks_str}. Output exactly {requirements_count} objects. {count_breakdown}
- Order: {order_instruction}. Requirement IDs in order: {requirements_text}
- First object = {first_id}, last = {last_id}. Assess the ENTIRE document against each requirement.

LOOP PREVENTION (critical): Never repeat the same sentence or phrase more than once in any single field. If you have stated the point, move on. Repeating fills tokens and breaks the JSON. Write each field once and close it.

Begin your response immediately with [ and output nothing before it."""


# Build gap user prompt large.
def _build_gap_user_prompt_large(
    *,
    frameworks_str: str,
    count_breakdown: str,
    first_id: str,
    last_id: str,
    policy_line: str,
    requirements_text: str,
    requirements_count: int,
    truncated: str,
) -> str:
    return f"""FRAMEWORK(S): {frameworks_str}
OUTPUT COUNT: {count_breakdown}
ORDER: First object must be for "{first_id}", last object for "{last_id}". Output in this exact order from first to last.
{policy_line}

Requirement IDs in order (one object each) — use these exact strings in the "requirement" field for each object in order: {requirements_text}

CRITICAL: Every object MUST have "policy", "framework", "requirement", and "description" filled. Object 1 → requirement = first ID in the list; object 2 → second ID; etc. Do not output objects that omit policy, framework, requirement, or description.

Assess the ENTIRE document below against every requirement above. For each requirement, decide status from the document: Compliant ONLY when the document clearly shows full, current implementation of the control; otherwise Partial or Gap. "Planned", "under review", "in development", "next quarter", "will be" → always Partial or Gap. For Partial or Gap: missingControls = non-empty array; recommendations = ONE sentence under 260 characters (no newlines, no pasted sections from the document).

DOCUMENT (assess this complete text):
---
{truncated}
---

Output the complete JSON array now. Start with [ and end with ]. No markdown."""


# Build gap user prompt small.
def _build_gap_user_prompt_small(
    *,
    frameworks_str: str,
    policy_name: str,
    requirements_with_titles: str,
    truncated: str,
) -> str:
    return f"""Perform a gap analysis of the following policy excerpt against {frameworks_str}.
Industry context: financial services. Return strict JSON only.

Requirements to assess — use ONLY these exact IDs, no others:
{requirements_with_titles}

CRITICAL: Every object you output must use one of the IDs listed
above. Do not invent new IDs. Do not use IDs not in this list.

=== POLICY EXCERPT (source: {policy_name}) ===
{truncated}
=== END ===

Return a JSON object in this exact format:
{{
  "framework": "{frameworks_str}",
  "industry": "financial services",
  "requirements": [
    {{
      "id": "<requirement id from the list above>",
      "title": "<requirement title from the list above>",
      "description": "<one sentence describing what this control requires an organisation to do>",
      "status": "<Compliant or Partial or Gap>",
      "severity": "<Low or Medium or High or Critical>",
      "gap": "<what is missing, or empty string if Compliant>",
      "remediation": "<one action sentence, or: Maintain current practice if Compliant>"
    }}
  ]
}}

Output one object per requirement ID listed above. JSON only."""


# Build gap completion prompt small.
def _build_gap_completion_prompt_small(
    frameworks_str: str,
    missing_ids: list[str],
    missing_titles: list[str],
    policy_name: str,
    truncated: str,
) -> str:
    """
    Builds a follow-up user prompt asking the model to assess only the
    requirements it missed in the first pass.
    """
    requirements_with_titles = "\n".join(
        [f"- {rid}: {title}" for rid, title in zip(missing_ids, missing_titles)]
    )
    requirements_count = len(missing_ids)

    return f"""You previously assessed a policy document but missed some 
requirements. Assess ONLY the requirements listed below — do not repeat 
any requirements you already assessed.

Missing requirements (id: title):
{requirements_with_titles}

RULES (same as before):
- status = one word only: Compliant, Partial, or Gap
- severity = one word only: Low, Medium, High, or Critical
- Output exactly {requirements_count} objects — one per missing requirement
- Nothing before {{ and nothing after }} — no notes no explanation

=== POLICY DOCUMENT (source: {policy_name}) ===
{truncated}
=== END OF DOCUMENT ===

Output a JSON object with only the missing requirements now.
Start with {{ and end with }}. No markdown. No explanation.

{{
  "framework": "{frameworks_str}",
  "industry": "financial services",
  "requirements": [
    ... one object per missing requirement ID above ...
  ]
}}"""


# Gap analysis max output tokens.
def gap_analysis_max_output_tokens(*, requirements_count: int, small_model: bool) -> int:
    """Cap generation length: small local models vs large / GRC."""
    if requirements_count <= 0:
        requirements_count = 1
    if small_model:
        return min(4096, requirements_count * 300)
    return min(8192, requirements_count * 600)


# Build gap prompt system and input.
def build_gap_prompt_system_and_input(
    document_text: str,
    frameworks: list[str],
    previous_gaps: list[dict[str, Any]] | None = None,
    document_name: str | None = None,
    model_id: str | None = None,
) -> tuple[str, str, str]:
    """Return (system_prompt, user_input, response_prefix). response_prefix is always empty (models must emit full JSON from [).
    model_id: resolved LM model slug — drives small vs large prompt sets."""
    meta = _gap_common_meta(frameworks, document_name)
    frameworks_str = meta["frameworks_str"]
    requirements_text = meta["requirements_text"]
    count_breakdown = meta["count_breakdown"]
    requirements_count = meta["requirements_count"]
    first_id = meta["first_id"]
    last_id = meta["last_id"]
    first_framework = meta["first_framework"]
    order_instruction = meta["order_instruction"]
    policy_instruction = meta["policy_instruction"]
    policy_line = meta["policy_line"]
    normalized = _normalize_extracted_text(document_text) if document_text else ""
    truncated = _truncate_for_prompt(normalized, MAX_DOCUMENT_CHARS)

    use_small = is_small_model(model_id)
    if use_small:
        policy_name = document_name or "document"
        ordered_frameworks = meta["ordered_frameworks"]
        requirement_ids = meta["requirements_list"]
        requirement_titles = [
            FRAMEWORK_REQUIREMENT_TITLES.get(fw, {}).get(rid, rid)
            for fw in ordered_frameworks
            for rid in FRAMEWORK_REQUIREMENT_IDS.get(fw, [])
        ]
        requirements_with_titles = "\n".join(
            [f"- {req_id}: {req_title}" for req_id, req_title in zip(requirement_ids, requirement_titles)]
        )
        return (
            SYSTEM_PROMPT_GAP_SMALL,
            _build_gap_user_prompt_small(
                frameworks_str=frameworks_str,
                policy_name=policy_name,
                requirements_with_titles=requirements_with_titles,
                truncated=truncated,
            ),
            "",
        )

    system_prompt = _build_gap_system_prompt_large(
        policy_instruction=policy_instruction,
        frameworks_str=frameworks_str,
        first_id=first_id,
        first_framework=first_framework,
        requirements_count=requirements_count,
        count_breakdown=count_breakdown,
        requirements_text=requirements_text,
        last_id=last_id,
        order_instruction=order_instruction,
    )
    user_input = _build_gap_user_prompt_large(
        frameworks_str=frameworks_str,
        count_breakdown=count_breakdown,
        first_id=first_id,
        last_id=last_id,
        policy_line=policy_line,
        requirements_text=requirements_text,
        requirements_count=requirements_count,
        truncated=truncated,
    )
    return (system_prompt, user_input, "")


# Fixed order for frameworks (used when multiple frameworks are selected).
FRAMEWORK_ORDER = ["PCI DSS", "ISO 27001", "NIST CSF", "SOC 2", "COBIT 2019"]

# Twelve representative controls per framework (single-request gap analysis).
ISO_27001_CONTROLS = [
    ("A.5.1.1", "Policies for information security"),
    ("A.6.1.1", "Information security roles and responsibilities"),
    ("A.8.1.1", "Inventory of assets"),
    ("A.9.1.1", "Access control policy"),
    ("A.9.2.3", "Management of privileged access rights"),
    ("A.10.1.1", "Policy on the use of cryptographic controls"),
    ("A.12.2.1", "Controls against malware"),
    ("A.12.4.1", "Event logging"),
    ("A.12.6.1", "Management of technical vulnerabilities"),
    ("A.15.1.1", "Information security policy for supplier relationships"),
    ("A.16.1.1", "Responsibilities and procedures for incident management"),
    ("A.18.1.1", "Identification of applicable legislation and contractual requirements"),
]

PCI_DSS_CONTROLS = [
    ("Req 1.3.1", "Inbound traffic to the CDE is restricted"),
    ("Req 3.5.1", "PAN is secured with strong cryptography"),
    ("Req 4.2.1", "Strong cryptography safeguards PAN during transmission"),
    ("Req 5.2.1", "An anti-malware solution is deployed on all system components"),
    ("Req 6.3.1", "Security vulnerabilities are identified and managed"),
    ("Req 7.2.1", "Access control model is defined and implemented"),
    ("Req 8.3.1", "All user access is authenticated via at least one factor"),
    ("Req 8.4.2", "MFA is implemented for all access into the CDE"),
    ("Req 10.2.1", "Audit logs capture all individual user access to cardholder data"),
    ("Req 10.4.1", "Log review processes cover all system components"),
    ("Req 12.3.1", "Risk assessment process is defined and documented"),
    ("Req 12.10.1", "Incident response plan exists and is ready to be activated"),
]

SOC2_CONTROLS = [
    ("CC1.1", "The entity demonstrates commitment to integrity and ethical values"),
    ("CC2.2", "The entity internally communicates information and responsibilities"),
    ("CC3.2", "The entity identifies risks to the achievement of its objectives"),
    ("CC4.1", "The entity selects develops and performs ongoing evaluations"),
    ("CC5.1", "The entity selects and develops control activities"),
    ("CC6.1", "Logical and physical access controls restrict access to information assets"),
    ("CC6.6", "Logical access security measures protect against external threats"),
    ("CC6.7", "Transmission integrity and confidentiality of information is protected"),
    ("CC7.1", "Vulnerabilities of system components are detected and monitored"),
    ("CC7.4", "Security incidents are responded to per the incident response programme"),
    ("CC8.1", "The entity authorises approves and manages changes to infrastructure"),
    ("CC9.2", "The entity assesses and manages risks associated with vendors and partners"),
]

NIST_CSF_CONTROLS = [
    ("GV.RM-01", "Risk management objectives are established and agreed to by stakeholders"),
    ("ID.AM-01", "IT hardware assets are inventoried"),
    ("ID.AM-02", "Software platforms and applications are inventoried"),
    ("ID.RA-01", "Vulnerabilities in assets are identified"),
    ("ID.RA-05", "Threats vulnerabilities likelihoods and impacts are used to understand risk"),
    ("PR.AA-01", "Identities and credentials for authorised users are managed"),
    ("PR.AA-03", "Users services and hardware are authenticated"),
    ("PR.DS-01", "The confidentiality integrity and availability of data-at-rest are protected"),
    ("PR.DS-02", "The confidentiality integrity and availability of data-in-transit are protected"),
    ("PR.PS-01", "Configuration management practices are established and applied"),
    ("DE.CM-01", "Networks and network services are monitored"),
    ("RS.MA-01", "The incident response plan is executed in coordination with relevant third parties"),
]

COBIT_2019_CONTROLS = [
    ("EDM01", "Ensured Governance Framework Setting and Maintenance"),
    ("EDM02", "Ensured Benefits Delivery"),
    ("EDM03", "Ensured Risk Optimisation"),
    ("EDM04", "Ensured Resource Optimisation"),
    ("EDM05", "Ensured Stakeholder Engagement"),
    ("APO01", "Managed I&T Management Framework"),
    ("APO12", "Managed Risk"),
    ("APO13", "Managed Security"),
    ("APO14", "Managed Data"),
    ("BAI06", "Managed IT Changes"),
    ("DSS05", "Managed Security Services"),
    ("MEA03", "Managed Compliance with External Requirements"),
]


# Control rows prefixed.
def _control_rows_prefixed(framework_short: str, controls: list[tuple[str, str]]) -> list[tuple[str, str]]:
    return [(f"{framework_short} {cid}", title) for cid, title in controls]


ISO_27001_CONTROL_ROWS = _control_rows_prefixed("ISO 27001", ISO_27001_CONTROLS)
PCI_DSS_CONTROL_ROWS = _control_rows_prefixed("PCI DSS", PCI_DSS_CONTROLS)
SOC2_CONTROL_ROWS = _control_rows_prefixed("SOC 2", SOC2_CONTROLS)
NIST_CSF_CONTROL_ROWS = _control_rows_prefixed("NIST CSF", NIST_CSF_CONTROLS)
COBIT_2019_CONTROL_ROWS = _control_rows_prefixed("COBIT 2019", COBIT_2019_CONTROLS)


# Explicit requirement IDs per framework, in first-to-last order (one object per requirement).
FRAMEWORK_REQUIREMENT_IDS: dict[str, list[str]] = {
    "PCI DSS": [r[0] for r in PCI_DSS_CONTROL_ROWS],
    "ISO 27001": [r[0] for r in ISO_27001_CONTROL_ROWS],
    "NIST CSF": [r[0] for r in NIST_CSF_CONTROL_ROWS],
    "SOC 2": [r[0] for r in SOC2_CONTROL_ROWS],
    "COBIT 2019": [r[0] for r in COBIT_2019_CONTROL_ROWS],
}

FRAMEWORK_REQUIREMENT_TITLES: dict[str, dict[str, str]] = {
    "PCI DSS": {r: t for r, t in PCI_DSS_CONTROL_ROWS},
    "ISO 27001": {r: t for r, t in ISO_27001_CONTROL_ROWS},
    "NIST CSF": {r: t for r, t in NIST_CSF_CONTROL_ROWS},
    "SOC 2": {r: t for r, t in SOC2_CONTROL_ROWS},
    "COBIT 2019": {r: t for r, t in COBIT_2019_CONTROL_ROWS},
}


# Get requirement ids for frameworks.
def get_requirement_ids_for_frameworks(frameworks: list[str]) -> list[str]:
    """Return requirement IDs in the same order as used in the gap-analysis prompt (for fill-by-position)."""
    ordered = [fw for fw in FRAMEWORK_ORDER if fw in (f.strip() for f in frameworks)]
    ids: list[str] = []
    for fw in ordered:
        ids.extend(FRAMEWORK_REQUIREMENT_IDS.get(fw, []))
    return ids


# Is incomplete requirement.
def _is_incomplete_requirement(g: dict[str, Any]) -> bool:
    """True if requirement is missing or only the framework name (no control number)."""
    req = (g.get("requirement") or "").strip()
    fw = (g.get("framework") or "").strip()
    if not req:
        return True
    if fw and req.lower() == fw.lower():
        return True
    # e.g. "PCI DSS" with no "10.2.1" part
    if fw and req.startswith(fw) and len(req) <= len(fw) + 1:
        return True
    return False


# Fill requirement ids by position.
def _fill_requirement_ids_by_position(
    gaps: list[dict[str, Any]], expected_requirement_ids: list[str] | None
) -> list[dict[str, Any]]:
    """When lengths match and a gap is missing requirement/framework, fill from expected_requirement_ids by index."""
    if not expected_requirement_ids or len(gaps) != len(expected_requirement_ids):
        return gaps
    for i, g in enumerate(gaps):
        if i >= len(expected_requirement_ids):
            break
        req_id = expected_requirement_ids[i]
        if not (g.get("requirement") or "").strip() or _is_incomplete_requirement(g):
            g["requirement"] = req_id
        if not (g.get("framework") or "").strip() and " " in req_id:
            g["framework"] = req_id.split(" ", 1)[0]
        if not (g.get("policy") or "").strip() or (g.get("policy") or "").strip() == "Unnamed":
            # Leave policy as-is; we don't have a single policy name from position
            pass
    return gaps


# Map training schema to internal.
def _map_training_schema_to_internal(raw_obj: dict[str, Any], policy_name: str, framework: str) -> dict[str, Any]:
    return {
        "policy": policy_name,
        "framework": framework,
        "requirement": raw_obj.get("id", "").strip(),
        "description": raw_obj.get("description", ""),
        "status": raw_obj.get("status", "Gap"),
        "severity": raw_obj.get("severity", "Medium"),
        "missingControls": [raw_obj["gap"]] if raw_obj.get("gap") else [],
        "recommendations": raw_obj.get("remediation", ""),
    }


# Framework name for training requirement.
def _framework_name_for_training_requirement(requirement_id: str, frameworks_csv: str) -> str:
    """Map a requirement ID to one selected framework name using FRAMEWORK_ORDER and FRAMEWORK_REQUIREMENT_IDS."""
    parts = {p.strip() for p in frameworks_csv.split(",") if p.strip()}
    ordered = [fw for fw in FRAMEWORK_ORDER if fw in parts]
    rid = (requirement_id or "").strip()
    for fw in ordered:
        if rid in FRAMEWORK_REQUIREMENT_IDS.get(fw, []):
            return fw
    if ordered:
        return ordered[0]
    return frameworks_csv.split(",")[0].strip() if frameworks_csv.strip() else ""


# Get missing requirement ids.
def get_missing_requirement_ids(
    results: list[dict],
    expected_ids: list[str],
) -> list[str]:
    """Return requirement IDs from expected_ids not present in results."""

    # Normalize a requirement cell for prefix-insensitive comparison.
    def normalise(rid: str) -> str:
        rid = rid.strip()
        for prefix in [
            "ISO 27001 ",
            "PCI DSS ",
            "SOC 2 ",
            "NIST CSF ",
            "COBIT 2019 ",
            "ISO27001 ",
            "PCIDSS ",
            "SOC2 ",
            "NISTCSF ",
        ]:
            if rid.startswith(prefix):
                rid = rid[len(prefix) :]
        return rid.strip()

    returned_normalised = {normalise(r.get("requirement", "")) for r in results}
    return [
        eid for eid in expected_ids if normalise(eid) not in returned_normalised
    ]


# Iter balanced object spans.
def _iter_balanced_object_spans(text: str, start: int = 0) -> list[tuple[int, int]]:
    """Return (start, end_exclusive) spans of top-level `{...}` in text, respecting strings and escapes."""
    spans: list[tuple[int, int]] = []
    i = start
    n = len(text)
    while i < n:
        if text[i] != "{":
            i += 1
            continue
        depth = 0
        obj_start = i
        in_string = False
        escape = False
        quote_char = None
        for j in range(i, n):
            c = text[j]
            if escape:
                escape = False
                continue
            if c == "\\" and in_string:
                escape = True
                continue
            if not in_string:
                if c == "{":
                    depth += 1
                elif c == "}":
                    depth -= 1
                    if depth == 0:
                        spans.append((obj_start, j + 1))
                        i = j + 1
                        break
                elif c in ('"', "'"):
                    in_string = True
                    quote_char = c
            elif c == quote_char:
                in_string = False
        else:
            break
    return spans


# Recover training schema requirements.
def _recover_training_schema_requirements(json_str: str, framework: str) -> dict[str, Any] | None:
    """Extract complete requirement objects from a truncated { \"requirements\": [ ... ] } wrapper."""
    m = re.search(r'"requirements"\s*:\s*\[', json_str)
    if not m:
        return None
    reqs: list[Any] = []
    for start, end in _iter_balanced_object_spans(json_str, m.end()):
        chunk = json_str[start:end]
        try:
            obj = json.loads(chunk)
            if isinstance(obj, dict):
                reqs.append(obj)
        except json.JSONDecodeError:
            continue
    if not reqs:
        return None
    return {
        "framework": framework,
        "industry": "financial services",
        "requirements": reqs,
    }


# Purpose: Parse small-model "training schema" JSON (requirements array) into internal gap dicts.
# Used by: main.py policy_gap_analysis / reanalyze / completion retries when is_small_model is true.
# Flow: Extract outer object, recover truncated arrays, map requirement IDs to framework names, normalize fields.
def parse_gaps_from_training_schema(raw: str, policy_name: str, framework: str) -> list[dict[str, Any]]:
    raw = re.sub(r"```json|```", "", raw).strip()
    # Find the outermost JSON object — stop at the last }}
    # This strips trailing notes like "Note: This output is..."
    match = re.search(r"\{.*\}", raw, re.DOTALL)
    if not match:
        raise ValueError("No JSON object found")

    # Trim to the last closing brace to drop trailing prose
    json_str = match.group()
    last_brace = json_str.rfind("}")
    if last_brace != -1:
        json_str = json_str[: last_brace + 1]

    parsed: dict[str, Any] | None = None
    try:
        parsed = json.loads(json_str)
    except json.JSONDecodeError:
        last_complete = json_str.rfind("},")
        if last_complete == -1:
            last_complete = json_str.rfind("}")
        if last_complete > 0:
            trimmed = json_str[: last_complete + 1]
            recovered = trimmed + "\n  ]\n}"
            try:
                parsed = json.loads(recovered)
                _LOG.warning(
                    "parse_gaps_from_training_schema: recovered truncated "
                    "JSON — %d objects",
                    len(parsed.get("requirements", [])),
                )
            except json.JSONDecodeError:
                parsed = None
        if parsed is None:
            parsed = _recover_training_schema_requirements(json_str, framework)
            if parsed is not None:
                _LOG.warning(
                    "parse_gaps_from_training_schema: recovered %d complete "
                    "objects from truncated response",
                    len(parsed.get("requirements", [])),
                )
        if parsed is None:
            raise ValueError(f"Could not parse JSON: {json_str[:200]}")
    requirements = parsed.get("requirements", [])
    if not isinstance(requirements, list):
        requirements = []
    out: list[dict[str, Any]] = []
    for r in requirements:
        if not isinstance(r, dict):
            continue
        rid = str(r.get("id", "")).strip()
        fw = _framework_name_for_training_requirement(rid, framework)
        mapped = _map_training_schema_to_internal(r, policy_name, fw)
        out.append(_presolve_gap_dict_user_spec(mapped))
    return out


# Repair array of array style objects.
def _repair_array_of_array_style_objects(text: str) -> str | None:
    """Convert malformed '[ \"key\": \"val\", ... ], [\"key\": ...]' (array-style 'objects') to valid '[ {...}, {...} ]'."""
    if not text or not text.strip().startswith("["):
        return None
    s = text
    # Object boundaries: " ], [" or "], [" -> " }, {"
    s = re.sub(r'\]\s*,\s*\[\s*"', ' }, { "', s)
    # First "object" may be bare: [ "status" -> [ { "status"
    s = re.sub(r'^\[\s*"', '[ { "', s, count=1)
    # End of each object (before comma): " ], " -> " }, "
    s = re.sub(r'"\s*\]\s*,\s*', '" }, ', s)
    # End of last object (before array close): " ] ]" at end -> " } ]" (keep trailing quote(s))
    s = re.sub(r'("+)\s*\]\s*\]\s*$', r'\1 } ]', s)
    if "}" in s and "{" in s:
        return s
    return None


# Repair concat objects into array.
def _repair_concat_objects_into_array(text: str) -> str | None:
    """Turn '}{' or '} \\n {' into '},{' and wrap in array if not already."""
    if "}" not in text or "{" not in text:
        return None
    s = re.sub(r"\}\s*\{", "},{", text)
    s = s.strip()
    if not s.startswith("["):
        s = "[" + s + "]"
    return s


# Repair wrap single object.
def _repair_wrap_single_object(text: str) -> str | None:
    """If text is a single {...}, return '[ {...} ]' so it parses as a one-element array."""
    t = text.strip()
    if t.startswith("{") and t.endswith("}") and "[" not in t:
        return "[" + t + "]"
    return None


# Extract array from content key.
def _extract_array_from_content_key(text: str) -> str | None:
    """If text is like '{\"content\": \"[ ... ]\"}' or LM Studio '{\"output\": [{\"content\": \"...\"}]}', return the inner string."""
    t = text.strip()
    if not t.startswith("{"):
        return None
    try:
        obj = json.loads(t)
        if not isinstance(obj, dict):
            return None
        # Direct keys: content, text
        inner = obj.get("content") or obj.get("text")
        if isinstance(inner, str) and inner.strip():
            return inner.strip()
        # LM Studio / API shape: {"output": [{"type": "message", "content": "[ ... ]"}]}
        output = obj.get("output")
        if isinstance(output, list) and output:
            first = output[0] if isinstance(output[0], dict) else None
            if first:
                inner = first.get("content") or first.get("text")
                if isinstance(inner, str) and inner.strip():
                    return inner.strip()
    except json.JSONDecodeError:
        pass
    return None


# Try parse json array.
def _try_parse_json_array(s: str) -> list[Any] | None:
    """Parse string as JSON; return list if it's an array, else None."""
    try:
        out = json.loads(s)
        return out if isinstance(out, list) else None
    except json.JSONDecodeError:
        return None


# Repair truncated json array.
def _repair_truncated_json_array(s: str) -> str:
    """Close a cut-off JSON array so json.loads may succeed."""
    s = s.strip()
    if s.endswith("]"):
        return s
    last_obj = s.rfind("},")
    if last_obj != -1:
        return s[: last_obj + 1] + "]"
    if s.startswith("["):
        return s + "]"
    return s


# Repair unclosed string arrays.
def _repair_unclosed_string_arrays(text: str) -> str:
    repaired = re.sub(
        r'("(?:missingControls|recommendations)":\s*\[[^\]]*?")\s*(?=,\s*"|}\s*[,\]]|}\s*$)',
        r"\1]",
        text,
        flags=re.DOTALL,
    )
    if repaired != text:
        _LOG.warning("_repair_unclosed_string_arrays: repaired unclosed array(s) in model output")
    return repaired


# Balance brackets.
def _balance_brackets(text: str) -> str:
    open_sq = text.count("[") - text.count("]")
    open_cu = text.count("{") - text.count("}")
    if open_sq > 0 or open_cu > 0:
        _LOG.warning("_balance_brackets: appending %s ] and %s }", open_sq, open_cu)
        text = text + "]" * max(open_sq, 0) + "}" * max(open_cu, 0)
    return text


# Try parse json array with recovery.
def _try_parse_json_array_with_recovery(text: str) -> list[Any] | None:
    arr = _try_parse_json_array(text)
    if arr is not None:
        return arr
    repaired = _repair_truncated_json_array(text)
    if repaired != text:
        arr = _try_parse_json_array(repaired)
        if arr is not None:
            return arr
    balanced = _balance_brackets(text)
    if balanced != text:
        arr = _try_parse_json_array(balanced)
        if arr is not None:
            return arr
    return None


# Presolve gap dict user spec.
def _presolve_gap_dict_user_spec(item: dict[str, Any]) -> dict[str, Any]:
    """Apply export-time fixes (status, severity, missingControls, 30-word rec) before _normalize_gaps."""
    VALID_KEYS = {
        "policy",
        "framework",
        "requirement",
        "description",
        "status",
        "severity",
        "missingControls",
        "recommendations",
        "gap",
    }
    item = {k: v for k, v in item.items() if k in VALID_KEYS}
    # Strip duplicate description — model sometimes outputs it twice
    # Keep only the first occurrence (already handled by dict key
    # uniqueness) but also clear it if it matches gap text
    desc = item.get("description", "")
    gap = item.get("gap", "")
    desc_s = str(desc) if desc is not None else ""
    gap_s = str(gap) if gap is not None else ""
    # If description is identical to gap, it's a copy error
    if desc_s and desc_s == gap_s:
        item["description"] = ""
    # If description contains newlines it's a document dump not a
    # framework description — already caught but add explicit check
    if desc_s and "\n" in desc_s:
        item["description"] = ""
    # Fix description — if it contains newlines or quotes it is a
    # document dump not a framework description — clear it
    description = item.get("description", "")
    if isinstance(description, str):
        d = description
    else:
        d = str(description or "")
    if (
        "\n" in d
        or d.count('"') > 2
        or len(d) > 200
        or any(
            p in d
            for p in [
                "===",
                "---",
                "This policy defines",
                "END OF DOCUMENT",
                "CRYPTOGRAPHY",
                "INCIDENT",
            ]
        )
    ):
        item["description"] = ""
    valid_statuses = {"Compliant", "Partial", "Gap"}
    valid_severities = {"High", "Medium", "Low"}
    out = dict(item)
    for key in (
        "policy",
        "framework",
        "requirement",
        "description",
        "status",
        "severity",
        "missingControls",
        "recommendations",
    ):
        if key not in out:
            out[key] = [] if key == "missingControls" else ""

    # Fix pipe-separated status e.g. "Compliant|Partial|Gap" or "Partial|Gap"
    status_raw = out.get("status", "Gap")
    if "|" in str(status_raw):
        parts = [p.strip() for p in str(status_raw).split("|") if p.strip()]
        if parts:
            priority = {"Gap": 0, "Partial": 1, "Compliant": 2}
            status = min(parts, key=lambda p: priority.get(p, 0))
            out["status"] = status

    # Fix pipe-separated severity e.g. "Medium|High|Critical"
    severity_raw = out.get("severity", "Medium")
    if "|" in str(severity_raw):
        parts = [p.strip() for p in str(severity_raw).split("|") if p.strip()]
        if parts:
            sev_priority = {"Critical": 0, "High": 1, "Medium": 2, "Low": 3}
            severity = min(parts, key=lambda p: sev_priority.get(p, 3))
            out["severity"] = severity

    status = str(out.get("status") or "").strip()
    if status not in valid_statuses:
        out["status"] = "Gap"
    sev = str(out.get("severity") or "").strip()
    if sev not in valid_severities:
        out["severity"] = "Medium"
    if out.get("status") in ("Partial", "Gap"):
        mc = out.get("missingControls")
        if mc is None or (isinstance(mc, list) and len(mc) == 0):
            out["missingControls"] = ["Gap identified but model did not specify — manual review required"]
    rec = out.get("recommendations", "")
    if isinstance(rec, list):
        rec = "; ".join(str(x).strip() for x in rec if str(x).strip())
    words = str(rec).split()
    if len(words) > 30:
        out["recommendations"] = " ".join(words[:30]).rstrip(",;") + "."
    else:
        out["recommendations"] = str(rec).strip()

    boilerplate_gap_phrases = [
        "does not specify frequency, owner, or evidence retention",
        "does not explicitly mandate",
        "but does not specify frequency",
        "The policy references",
        "does not mention this control",
        "The document mentions this control but",
    ]
    mc_gap = out.get("missingControls")
    if isinstance(mc_gap, list) and mc_gap:
        combined_gap = " ".join(str(x) for x in mc_gap)
        if any(p in combined_gap for p in boilerplate_gap_phrases):
            if out.get("status") == "Compliant":
                out["missingControls"] = []
            else:
                out["missingControls"] = ["Specific gap not identified — manual review recommended."]

    gap_text = str(out.get("gap", "") or "")
    if not gap_text.strip() and isinstance(out.get("missingControls"), list):
        gap_text = " ".join(str(x) for x in out["missingControls"])
    if out.get("status") in ("Partial", "Gap") and any(
        p in gap_text for p in boilerplate_gap_phrases
    ):
        out["gap"] = ""
        out["missingControls"] = []

    boilerplate_remediation_phrases = [
        "define owner, cadence, and required evidence artefacts",
        "tie into the GRC register",
        "Draft and approve a control addressing",
    ]
    remediation_text = str(out.get("recommendations", "") or "")
    if any(p in remediation_text for p in boilerplate_remediation_phrases):
        if out.get("status") == "Compliant":
            out["recommendations"] = "Maintain current practice and capture evidence each review cycle."
        else:
            out["recommendations"] = "Review and implement this control as required by the applicable framework."

    # Sanitise description
    description = str(out.get("description", "") or "")
    desc_words = description.split()
    if len(desc_words) > 20:
        description = " ".join(desc_words[:20]).rstrip(",;") + "."
    if not description.strip():
        description = "No description available."
    doc_ref_phrases = [
        "the policy",
        "the document",
        "this document",
        "the excerpt",
        "ANFS",
        "the organisation states",
        "as stated in",
    ]
    if any(p.lower() in description.lower() for p in doc_ref_phrases):
        description = "No description available."
    out["description"] = description
    return out


# Strip outer markdown fences.
def _strip_outer_markdown_fences(raw: str) -> str:
    s = (raw or "").strip()
    s = re.sub(r"^```(?:json)?\s*", "", s, flags=re.IGNORECASE)
    s = re.sub(r"\s*```\s*$", "", s)
    return s.strip()


# Try parse json object.
def _try_parse_json_object(s: str) -> dict[str, Any] | None:
    """Parse string as JSON; return dict if it's an object, else None."""
    try:
        out = json.loads(s)
        return out if isinstance(out, dict) else None
    except json.JSONDecodeError:
        return None


# Try parse json object loose.
def _try_parse_json_object_loose(s: str) -> dict[str, Any] | None:
    """Like _try_parse_json_object but also tries the first top-level {...} span (preamble/junk outside)."""

    # Single pass: strict parse then scan first balanced object span.
    def _attempt(working: str) -> dict[str, Any] | None:
        o = _try_parse_json_object(working)
        if o is not None:
            return o
        ws = (working or "").strip()
        i = ws.find("{")
        if i < 0:
            return None
        depth = 0
        in_str = False
        esc = False
        for j in range(i, len(ws)):
            ch = ws[j]
            if in_str:
                if esc:
                    esc = False
                elif ch == "\\":
                    esc = True
                elif ch == '"':
                    in_str = False
                continue
            if ch == '"':
                in_str = True
                continue
            if ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
                if depth == 0:
                    return _try_parse_json_object(ws[i : j + 1])
        return None

    s_stripped = (s or "").strip()
    out = _attempt(s_stripped)
    if out is not None:
        return out
    balanced = _balance_brackets(s_stripped)
    if balanced != s_stripped:
        return _attempt(balanced)
    return None


# Should hoist nested gap.
def _should_hoist_nested_gap(el: dict[str, Any]) -> bool:
    """True if a dict inside missingControls is clearly a full gap row mistakenly nested (common small-model glitch)."""
    if not _looks_like_gap_object(el):
        return False
    if (el.get("requirement") or "").strip():
        return True
    return bool((el.get("policy") or "").strip() and (el.get("framework") or "").strip())


# Hoist nested gaps from missing controls.
def _hoist_nested_gaps_from_missing_controls(items: list[Any]) -> list[dict[str, Any]]:
    """Pull gap objects out of missingControls arrays into top-level rows (preserves order)."""
    out: list[dict[str, Any]] = []
    for x in items:
        if not isinstance(x, dict):
            continue
        row = dict(x)
        mc = row.get("missingControls")
        hoisted: list[dict[str, Any]] = []
        if isinstance(mc, list):
            kept: list[Any] = []
            for el in mc:
                if isinstance(el, dict) and _should_hoist_nested_gap(el):
                    hoisted.append(dict(el))
                elif isinstance(el, dict):
                    try:
                        kept.append(json.dumps(el, ensure_ascii=False)[:4000])
                    except (TypeError, ValueError):
                        kept.append(str(el))
                else:
                    kept.append(el)
            row["missingControls"] = kept
        out.append(row)
        out.extend(hoisted)
    return out


# Normalize response text.
def _normalize_response_text(ai_text: str, response_prefix: str | None) -> str:
    """Strip preamble, code fences, fix trailing comma. Return text to parse."""
    text = (ai_text or "").strip()
    # Unwrap API-style {"content": "..."} so we parse the inner part
    inner = _extract_array_from_content_key(text)
    if inner is not None:
        text = inner
    # Keep only from first [ to last ] (drops "The task is..." etc.)
    first_bracket = text.find("[")
    if first_bracket >= 0:
        last_bracket = text.rfind("]")
        if last_bracket > first_bracket:
            text = text[first_bracket : last_bracket + 1]
    # Merge multiple arrays into one: "[ {...} ] [ {...} ]" -> "[ {...}, {...} ]"
    if re.search(r"\]\s*\[\s*", text):
        parts = re.split(r"\]\s*\[\s*", text)
        if len(parts) > 1:
            text = parts[0].rstrip() + ", ".join(p.strip() for p in parts[1:])
    # Also try first { to last } if no array found (we'll wrap in array later)
    if "[" not in text and "{" in text:
        first_brace = text.find("{")
        last_brace = text.rfind("}")
        if last_brace > first_brace:
            text = text[first_brace : last_brace + 1]
    # Strip markdown code fences (e.g. ```json\n...\n```)
    code_fence = re.search(r"^```(?:json)?\s*\n?([\s\S]*?)\n?```\s*$", text, re.IGNORECASE)
    if code_fence:
        text = code_fence.group(1).strip()
    if response_prefix and not text.strip().startswith("["):
        text = (response_prefix + text).strip()
    # Fix trailing comma before ] so JSON is valid
    text = re.sub(r",\s*\]", "]", text)
    return text


# Gaps from list.
def _gaps_from_list(arr: list[Any], expected_requirement_ids: list[str] | None) -> list[dict[str, Any]]:
    """Convert list of raw items to normalized gaps and fill requirement IDs by position. Drops gaps with incomplete requirement ID (e.g. framework name only)."""
    arr = _hoist_nested_gaps_from_missing_controls(arr if isinstance(arr, list) else [])
    if not arr or not all(isinstance(x, dict) for x in arr):
        return []
    presolved = [_presolve_gap_dict_user_spec(dict(x)) for x in arr]
    filled = _fill_requirement_ids_by_position(_normalize_gaps(presolved), expected_requirement_ids)
    return [g for g in filled if not _is_incomplete_requirement(g)]


# Purpose: Turn raw LLM text into normalized gap dicts (arrays, wrapped objects, repairs, hoisting).
# Used by: main.py (policy gap, Egyptian legal, dual validation), egyptian_legal helpers; tests/test_policy_gap_parse.py.
# Flow: Prefer parsing top-level requirements/gaps before string-array repair; then bracket/array extraction, JSON repairs, _gaps_from_list.
def parse_gaps_from_response(
    ai_text: str,
    response_prefix: str | None = None,
    expected_requirement_ids: list[str] | None = None,
    requirements_count: int | None = None,
) -> list[dict[str, Any]]:
    """Parse the AI response into a list of gap objects. Tries multiple formats and repairs so model output variations are handled."""
    if not ai_text and not response_prefix:
        return []
    raw = _strip_outer_markdown_fences(ai_text or "")
    expected_n = requirements_count
    if expected_n is None and expected_requirement_ids:
        expected_n = len(expected_requirement_ids)

    # Emit a log line when parsed gap count differs from the expected requirement count.
    def _warn_count(out: list[dict[str, Any]]) -> list[dict[str, Any]]:
        if expected_n is not None and len(out) != expected_n:
            _LOG.warning("Expected %s gap objects, got %s", expected_n, len(out))
        return out

    # If raw text is a JSON object with requirements/gaps array, parse and normalize rows.
    def _try_top_level_requirements(r: str) -> list[dict[str, Any]] | None:
        # 0) Top-level { "requirements": [...] } or { "gaps": [...] } (some local models ignore the JSON-array instruction)
        obj0 = _try_parse_json_object_loose(r.strip())
        if obj0 is None:
            return None
        for key in ("requirements", "gaps"):
            if key in obj0 and isinstance(obj0[key], list):
                out = _gaps_from_list(obj0[key], expected_requirement_ids)
                if out:
                    return out
        return None

    # Parse top-level object before _repair_unclosed_string_arrays: that repair can break valid JSON when
    # missingControls mixes strings with nested gap objects (hoist tests; real model output).
    early = _try_top_level_requirements(raw)
    if early is not None:
        return _warn_count(early)

    raw = _repair_unclosed_string_arrays(raw)
    early = _try_top_level_requirements(raw)
    if early is not None:
        return _warn_count(early)

    text = _normalize_response_text(raw, response_prefix)

    # 1) Direct parse as JSON array (with truncated-array recovery)
    arr = _try_parse_json_array_with_recovery(text)
    if arr is not None:
        out = _gaps_from_list(arr, expected_requirement_ids)
        if out:
            return _warn_count(out)

    # 2) Repair array-style "objects" ([ "key": "val" ], [ "key": "val" ]) -> [{}, {}]
    repaired = _repair_array_of_array_style_objects(text)
    if repaired:
        arr = _try_parse_json_array_with_recovery(repaired)
        if arr is not None:
            out = _gaps_from_list(arr, expected_requirement_ids)
            if out:
                return _warn_count(out)

    # 3) Single object with "gaps" / "requirements" key: { "gaps": [ ... ] }
    obj = _try_parse_json_object(text)
    if obj is None and text.strip().startswith("{"):
        obj = _try_parse_json_object_loose(text)
    if obj is not None:
        for key in ("gaps", "requirements"):
            if key in obj and isinstance(obj[key], list):
                out = _gaps_from_list(obj[key], expected_requirement_ids)
                if out:
                    return _warn_count(out)
        # Single object as one-element array
        if _looks_like_gap_object(obj):
            out = _gaps_from_list([obj], expected_requirement_ids)
            if out:
                return _warn_count(out)

    # 4) Concatenated objects: }{ or } \n { -> },{ and wrap in []
    concat_repaired = _repair_concat_objects_into_array(text)
    if concat_repaired:
        arr = _try_parse_json_array_with_recovery(concat_repaired)
        if arr is not None:
            out = _gaps_from_list(arr, expected_requirement_ids)
            if out:
                return _warn_count(out)

    # 5) Single {...} wrapped as array
    wrap_repaired = _repair_wrap_single_object(text)
    if wrap_repaired:
        arr = _try_parse_json_array_with_recovery(wrap_repaired)
        if arr is not None:
            out = _gaps_from_list(arr, expected_requirement_ids)
            if out:
                return _warn_count(out)

    # 6) Array substring: try first [ ... ] segment only (in case of trailing junk)
    array_match = re.search(r"\[[\s\S]*\]", text)
    if array_match:
        segment = array_match.group(0)
        if segment != text:
            arr = _try_parse_json_array_with_recovery(segment)
            if arr is not None:
                out = _gaps_from_list(arr, expected_requirement_ids)
                if out:
                    return _warn_count(out)
            repaired = _repair_array_of_array_style_objects(segment)
            if repaired:
                arr = _try_parse_json_array_with_recovery(repaired)
                if arr is not None:
                    out = _gaps_from_list(arr, expected_requirement_ids)
                    if out:
                        return _warn_count(out)

    # 7) Extract every top-level {...} and treat as list (handles no brackets, mixed formatting)
    if "{" in text:
        try:
            objects = _extract_json_objects(text)
            if objects:
                return _warn_count(_gaps_from_list(objects, expected_requirement_ids))
        except Exception:
            pass

    return []


# Build gap validation prompt system and input.
def build_gap_validation_prompt_system_and_input(
    document_text: str,
    frameworks: list[str],
    first_pass_gaps: list[dict[str, Any]],
    document_name: str | None = None,
) -> tuple[str, str, str]:
    """
    Second pass: validator sees policy excerpt + first model JSON; returns same schema / order as primary.
    Uses the same response_prefix as primary so parse_gaps_from_response works.
    """
    meta = _gap_common_meta(frameworks, document_name)
    frameworks_str = meta["frameworks_str"]
    requirements_text = meta["requirements_text"]
    count_breakdown = meta["count_breakdown"]
    requirements_count = meta["requirements_count"]
    first_id = meta["first_id"]
    last_id = meta["last_id"]
    order_instruction = meta["order_instruction"]
    policy_instruction = meta["policy_instruction"]
    policy_line = meta["policy_line"]

    normalized = _normalize_extracted_text(document_text) if document_text else ""
    truncated = _truncate_for_prompt(normalized, MAX_DOCUMENT_CHARS)

    first_json = json.dumps(first_pass_gaps, ensure_ascii=False, indent=2)
    max_json = 60000
    if len(first_json) > max_json:
        first_json = first_json[:max_json] + "\n\n[First-pass JSON truncated for length.]"

    system_prompt = f"""You are an independent compliance validator. Another model produced FIRST_PASS_JSON below from the same policy document.
Your job: verify each requirement against the DOCUMENT excerpt and FIRST_PASS_JSON. Correct any wrong status, severity, missingControls, or recommendations.
Your reply must be ONLY a JSON array — no markdown, no preamble — same shape as the primary assessor.

=== STRICT COMPLIANT RULES (enforce these on every row) ===

{compliant_checklist_block("requirement")}

{planned_future_rule_block()}

RULES (non-negotiable):
- Output exactly {requirements_count} objects in the same order: requirement IDs must match this list order: {requirements_text}
- recommendations: at most one short sentence (under 300 characters) per row; no (a)(b)(c) lists, no repeated paragraphs, no essay-style text.
- Same eight keys per object as the primary pass: policy, framework, requirement, description, status, severity, missingControls, recommendations.
- Use the DOCUMENT as source of truth. If the first pass was too lenient (e.g. Compliant without clear proof of full current implementation), lower status to Partial or Gap.
- If the first pass was Partial or Gap, do NOT relabel as Compliant unless the document clearly satisfies the three-point Compliant checklist above. When unsure, keep Partial or Gap.
- Preserve severity and recommendations from the first pass when they look correct. Only change them when the document and first pass together show they are wrong (e.g. a Compliant row being downgraded to Gap needs missingControls + recommendations added).
- {policy_instruction}

{truncation_guidance_block()}

Output: ONE JSON array only. Total {requirements_count} objects. First object = {first_id}, last = {last_id}. {order_instruction}"""

    user_input = f"""FRAMEWORK(S): {frameworks_str}
OUTPUT COUNT: {count_breakdown}
ORDER: First object must be for "{first_id}", last object for "{last_id}".
{policy_line}

Requirement IDs in order (one object each): {requirements_text}

DOCUMENT (excerpt):
---
{truncated}
---

FIRST_PASS_JSON (from the first model — validate and correct each row):
{first_json}

Output the complete corrected JSON array now. Start with [ and end with ]. No markdown. Exactly {requirements_count} objects in the same requirement order. Each object: curly braces, all eight keys."""
    return (system_prompt, user_input, "")


# Status rank.
def _status_rank(s: str) -> int:
    x = (s or "").strip().lower()
    if x == "compliant":
        return 0
    if x == "partial":
        return 1
    if x in ("gap", "non-compliant", "noncompliant"):
        return 2
    return 1


# Merge two gap rows.
def _merge_two_gap_rows(primary: dict[str, Any], secondary: dict[str, Any]) -> dict[str, Any]:
    """
    Merge one primary row with validator row.
    - Primary Partial/Gap + validator Compliant → keep primary (ignore upgrade to Compliant).
    - Primary Compliant + validator Partial/Gap → use validator (downgrade allowed).
    - Validator stricter than primary (e.g. Partial→Gap) → use validator row with ids from primary.
    - Validator more lenient than primary (e.g. Gap→Partial) → keep primary.
    """
    r1 = _status_rank(str(primary.get("status", "")))
    r2 = _status_rank(str(secondary.get("status", "")))
    if r1 >= 1 and r2 == 0:
        return dict(primary)
    if r1 == 0 and r2 >= 1:
        out = dict(secondary)
        for k in ("policy", "framework", "requirement", "description"):
            if primary.get(k) is not None and str(primary.get(k)).strip():
                out[k] = primary[k]
        return out
    if r2 > r1:
        out = dict(secondary)
        for k in ("policy", "framework", "requirement", "description"):
            if primary.get(k) is not None and str(primary.get(k)).strip():
                out[k] = primary[k]
        return out
    return dict(primary)


# Purpose: Combine primary gap analysis with a second-pass validator model row-by-row.
# Used by: main.py _maybe_dual_validate_gaps when POLICY_GAP_DUAL_VALIDATION_ENABLED / explicit flag.
# Flow: Zip primary and validated by index, _merge_two_gap_rows picks stronger evidence per field; tail primary rows unchanged.
def merge_primary_and_validated_gaps(
    primary: list[dict[str, Any]],
    validated: list[dict[str, Any]] | None,
    expected_requirement_ids: list[str] | None,
) -> list[dict[str, Any]]:
    """Pair rows by index (same order as expected IDs). If lengths differ, merge only overlapping prefix; append rest of primary."""
    if not validated:
        return [dict(g) for g in primary]
    out: list[dict[str, Any]] = []
    n = min(len(primary), len(validated))
    for i in range(n):
        out.append(_merge_two_gap_rows(primary[i], validated[i]))
    for j in range(n, len(primary)):
        out.append(dict(primary[j]))
    return out


# Looks like gap object.
def _looks_like_gap_object(obj: dict[str, Any]) -> bool:
    """True if dict has at least one key that indicates it's a gap/assessment object."""
    keys = set(k.lower() for k in obj.keys())
    return bool(
        keys
        & {
            "requirement",
            "framework",
            "status",
            "missingcontrols",
            "severity",
            "policy",
            "description",
            "recommendations",
            "gap",
            "remediation",
            "id",
        }
    )


# Extract json objects.
def _extract_json_objects(text: str) -> list[dict[str, Any]]:
    """Find each top-level {...} in text, parse as JSON, return list of dicts. Accepts any object that looks like a gap row."""
    result: list[dict[str, Any]] = []
    i = 0
    while i < len(text):
        if text[i] != "{":
            i += 1
            continue
        depth = 0
        start = i
        in_string = False
        escape = False
        quote_char = None
        for j in range(i, len(text)):
            c = text[j]
            if escape:
                escape = False
                continue
            if c == "\\" and in_string:
                escape = True
                continue
            if not in_string:
                if c == "{":
                    depth += 1
                elif c == "}":
                    depth -= 1
                    if depth == 0:
                        try:
                            obj = json.loads(text[start : j + 1])
                            if isinstance(obj, dict) and _looks_like_gap_object(obj):
                                result.append(obj)
                        except json.JSONDecodeError:
                            pass
                        i = j + 1
                        break
                elif c in ('"', "'"):
                    in_string = True
                    quote_char = c
            elif c == quote_char:
                in_string = False
        else:
            i += 1
    return result


# Model sometimes returns framework/requirement with underscores or shorthand; map to canonical names.
FRAMEWORK_UNDERSCORE_TO_CANONICAL = {
    "ISO_27001": "ISO 27001",
    "PCI_DSS": "PCI DSS",
    "NIST_CSF": "NIST CSF",
    "SOC_2": "SOC 2",
}
# Short or alternate framework names -> canonical (e.g. "ISO" when requirement is ISO 27001)
FRAMEWORK_ALIAS_TO_CANONICAL = {
    "ISO": "ISO 27001",
}


# Phrases that indicate planned/future implementation — if assessment text contains these, status must not be Compliant.
PLANNED_FUTURE_PHRASES = (
    "planned",
    "under review",
    "in development",
    "to be formalized",
    "next quarter",
    "will be",
    "being phased out",
    "to be implemented",
    "scheduled for",
    "roadmap",
)


# Text suggests planned or future.
def _text_suggests_planned_or_future(text: str) -> bool:
    """True if text contains language indicating planned/future, not current implementation."""
    if not text or not isinstance(text, str):
        return False
    lower = text.lower()
    return any(phrase in lower for phrase in PLANNED_FUTURE_PHRASES)


# Model sometimes copies old prompt examples into description/recommendations; treat as unreliable.
_PROMPT_PLACEHOLDER_MARKERS = (
    "wc-plh",
    "synthetic-example",
    "fictional placeholder",
    "not from any real document",
    "document_quote",
    "placeholder sentence",
    "example policy name",
)


# Text is prompt placeholder.
def _text_is_prompt_placeholder(text: str) -> bool:
    if not text or not isinstance(text, str):
        return False
    lower = text.lower()
    return any(m in lower for m in _PROMPT_PLACEHOLDER_MARKERS)


# Small local models often emit runaway "recommendations" (repeated essays) and break LM Studio.
_RECOMMENDATION_MAX_LEN = 300
_RECOMMENDATION_BOILERPLATE_CUTS = (
    "The recommendations provided above are intended",
    "It is also important for the organisation to consider",
    "It is also important for the organization to consider",
    "These may include industry-specific standards",
)


# Dedupe repeated opening ngram.
def _dedupe_repeated_opening_ngram(s: str) -> str:
    """
    Stutter: the model repeats the same opening ~50–100 chars in one run-on line
    (until max_output_tokens). Keep text before the second copy of a long opening span.
    """
    s = (s or "").strip()
    if len(s) < 200:
        return s
    for n in (96, 72, 56, 40):
        if len(s) < n * 2 + 20:
            continue
        head = s[:n]
        at = s.find(head, n)  # second occurrence
        if at != -1 and 60 <= at <= min(12000, len(s) - n - 1):
            return s[:at].rstrip()
    return s


# Dedupe cyclic recommendation sentences.
def _dedupe_cyclic_recommendation_sentences(s: str) -> str:
    """
    Break when a sentence reappears (A B C A B ... or A B A B ...).
    Keeps output short enough that one row cannot exhaust the LM token budget.
    """
    s = (s or "").strip()
    if len(s) < 200:
        return s
    parts = re.split(r"(?<=[.!?])\s+", s)
    parts = [p.strip() for p in parts if p.strip()]
    if len(parts) < 2:
        return s
    seen: set[str] = set()
    out: list[str] = []
    for p in parts:
        sig = p[:72].lower()
        if sig in seen and len(" ".join(out)) > 30:
            break
        seen.add(sig)
        out.append(p)
        if len(" ".join(out)) >= 320:
            break
    t = " ".join(out)
    if len(t) < 20:
        return s
    return t


# Collapse multiline recommendation.
def _collapse_multiline_recommendation(s: str) -> str:
    """
    Models often paste whole policy sections into recommendations (newlines, tables).
    Keep a single short line: first paragraph only when bulk paste is detected.
    """
    s = (s or "").strip()
    if not s or "\n" not in s:
        return s
    first, _, rest = s.partition("\n")
    first = first.strip()
    rest = rest.strip()
    low_rest = rest.lower()
    low_all = s.lower()
    table_or_iso_dump = "|" in rest or "|" in first or "iso/iec" in low_rest or "iso/iec" in low_all
    if len(s) > 260 or len(rest) > 100 or table_or_iso_dump:
        return first
    return s.replace("\n", " ").strip()


# Truncate repetitive recommendation.
def _truncate_repetitive_recommendation(s: str) -> str:
    """Strip model ramble: cut at known boilerplate loops, then cap length."""
    s = (s or "").strip()
    if not s:
        return s
    for marker in _RECOMMENDATION_BOILERPLATE_CUTS:
        i = s.find(marker)
        # Cut once legitimate opening sentence(s) passed; low threshold catches 8B ramble early
        if i >= 40:
            s = s[:i].rstrip().rstrip(",;:")
            break
    if len(s) <= _RECOMMENDATION_MAX_LEN:
        return s
    cut = s[: _RECOMMENDATION_MAX_LEN]
    sp = cut.rfind(" ")
    if sp > _RECOMMENDATION_MAX_LEN // 3:
        cut = cut[:sp]
    else:
        cut = cut.rstrip()
    return cut.rstrip(" ,;—-") + " …"


# Normalize gaps.
def _normalize_gaps(raw: list[Any]) -> list[dict[str, Any]]:
    """Ensure each gap has required keys and correct types. Override Compliant→Partial when text implies placeholder or planned/future."""
    result = []
    for i, item in enumerate(raw):
        if not isinstance(item, dict):
            continue
        fw = str(item.get("framework") or item.get("Framework") or "").strip()
        # Map prompt alias / underscore variants to canonical names
        if fw == "Trust Services Criteria":
            fw = "SOC 2"
        if fw in FRAMEWORK_UNDERSCORE_TO_CANONICAL:
            fw = FRAMEWORK_UNDERSCORE_TO_CANONICAL[fw]
        if fw in FRAMEWORK_ALIAS_TO_CANONICAL:
            fw = FRAMEWORK_ALIAS_TO_CANONICAL[fw]
        status = str(item.get("status") or item.get("Status") or "Gap").strip() or "Gap"
        sev = str(item.get("severity") or item.get("Severity") or "Medium").strip() or "Medium"
        if sev.lower() == "critical":
            sev = "High"
        severity = sev
        missing_controls = _ensure_str_list(item.get("missingControls") or item.get("missing_controls"))
        raw_desc_early = str(item.get("description") or item.get("Description") or "").strip()
        preliminary_rec = _str_from_recommendations(
            item.get("recommendations") or item.get("Recommendations")
        )
        probe_text = f"{raw_desc_early} {preliminary_rec}".strip()
        placeholder_demoted_compliant = False
        if _text_is_prompt_placeholder(probe_text):
            if status == "Compliant":
                status = "Partial"
                if severity == "Low":
                    severity = "Medium"
                placeholder_demoted_compliant = True
                if not missing_controls:
                    missing_controls = [
                        "Assessment text looks like prompt scaffolding, not policy substance for this requirement."
                    ]
        if status == "Compliant" and _text_suggests_planned_or_future(probe_text):
            status = "Partial"
            if severity == "Low":
                severity = "Medium"
            if not missing_controls:
                missing_controls = ["Implementation planned or future; not yet in place."]
        req = str(item.get("requirement") or item.get("Requirement") or "").strip()
        # Normalize requirement: undo underscore format (e.g. ISO_27001_A.5.1 -> ISO 27001 A.5.1)
        for und, can in FRAMEWORK_UNDERSCORE_TO_CANONICAL.items():
            if req.startswith(und + "_"):
                req = can + " " + req[len(und) + 1 :].lstrip("_")
                break
        # Incomplete: LLM output only framework name with no control number (e.g. "PCI DSS"). Clear so fill-by-position can set full ID, or gap will be dropped later.
        if fw and req.strip().lower() == fw.strip().lower():
            req = ""
        # Prepend framework when requirement is short (e.g. "A.5.1" -> "ISO 27001 A.5.1")
        if req and fw and not req.upper().startswith(fw.upper()):
            req = f"{fw} {req}"
        rec = _str_from_recommendations(item.get("recommendations") or item.get("Recommendations"))
        if placeholder_demoted_compliant and not rec.strip():
            rec = (
                f"Strengthen the description and missingControls so they reflect actual policy content for {req}, "
                "or keep Partial with concrete gaps for this requirement only."
            )
        rec = _dedupe_repeated_opening_ngram(rec)
        rec = _dedupe_cyclic_recommendation_sentences(rec)
        rec = _collapse_multiline_recommendation(rec)
        rec = _truncate_repetitive_recommendation(rec)
        if status == "Partial" and not missing_controls:
            missing_controls = [
                "Model marked Partial without listing gaps; review document against this requirement."
            ]
        if status == "Gap" and not missing_controls:
            missing_controls = ["No substantive coverage found in document for this requirement."]
        if status in ("Partial", "Gap") and not rec.strip():
            rec = "Align missingControls with one concrete policy change for this requirement."
        raw_desc = str(item.get("description") or item.get("Description") or "").strip()
        description = raw_desc
        if not description:
            description = "No description available."
        else:
            dwords = description.split()
            if len(dwords) > 20:
                description = " ".join(dwords[:20]).rstrip(",;") + "."
        gap = {
            "policy": str(item.get("policy") or item.get("Policy") or "").strip() or "Unnamed",
            "framework": fw,
            "requirement": req,
            "description": description,
            "status": status,
            "severity": severity,
            "missingControls": missing_controls,
            "recommendations": rec,
        }
        result.append(gap)
    return result


# Ensure str list.
def _ensure_str_list(val: Any) -> list[str]:
    if isinstance(val, list):
        return [str(x) for x in val]
    return []


# Str from recommendations.
def _str_from_recommendations(val: Any) -> str:
    """recommendations can be string or array from the model; return a single string."""
    if val is None:
        return ""
    if isinstance(val, list):
        return "; ".join(str(x).strip() for x in val if str(x).strip())
    return str(val).strip()

