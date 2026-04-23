"""
Shared system-prompt building blocks used by policy_gap.py and egyptian_legal.py.

These are the sections that were previously duplicated verbatim in each file. Keeping
them in one place means a wording tweak (e.g. tightening the Compliant definition)
only has to be made once, and both analyzers stay consistent.

Every helper returns a plain string — embed it into the f-string prompt with the
surrounding context that the specific analyzer needs.
"""

from __future__ import annotations


# Compliant checklist block.
def compliant_checklist_block(requirement_label: str = "requirement") -> str:
    """
    Return the strict three-point COMPLIANT checklist plus PARTIAL/GAP fallbacks.

    ``requirement_label`` is the phrase used inside the checklist — e.g. "requirement"
    for generic frameworks or "Egyptian legal requirement" for the legal analyzer.
    """
    return f"""COMPLIANT — Use ONLY when ALL three are true. If any is false, use Partial or Gap.
  (1) You have a VERBATIM QUOTE from the document: the exact words that appear in the document, in quotes. Not a summary. Not "Section X states...". The actual sentence or phrase from the document.
  (2) The quote describes something CURRENTLY IN PLACE. Not planned. Not "will be". Not "under review", "in development", "to be formalized", "next quarter", "being phased out". If the document says it is planned or future → you MUST use Partial or Gap.
  (3) The quote directly shows that the {requirement_label} is fully met (full implementation, no caveats).
  If you are not sure about (1), (2), or (3) → do NOT use Compliant. Use Partial or Gap."""


# Planned future rule block.
def planned_future_rule_block() -> str:
    """Restates the planned/future → not-compliant rule. Useful at the end of a prompt."""
    return """PLANNED / FUTURE = NOT COMPLIANT:
  - If the document says the control or practice is planned, under review, in development, to be formalized, coming next quarter, will be implemented, or being phased out → status MUST be Partial or Gap. missingControls MUST list what is not yet in place."""


# Severity guidance block.
def severity_guidance_block() -> str:
    """Generic severity guidance (High / Medium / Low) for gap-style assessors."""
    return """SEVERITY:
  - High — the control protects a high-impact area (e.g. access control, encryption of sensitive data, incident response, audit logging, cardholder/PII data handling, legally-mandated notifications) and its absence creates direct exposure.
  - Medium — the control is important but has compensating practices elsewhere in the document, or the gap is partial rather than total.
  - Low — the control is minor, administrative, or the gap is cosmetic (e.g. missing review cadence for a control that is otherwise sound).
  - Compliant rows should still carry a severity (it indicates the inherent importance of the control, not the size of the gap)."""


# Recommendations guidance block.
def recommendations_guidance_block() -> str:
    """Generic guidance for the ``recommendations`` field."""
    return """RECOMMENDATIONS:
  - One concise sentence describing the concrete change needed (e.g. "Add an explicit 90-day password rotation policy and reference it in section 3.2").
  - Always action-oriented — start with a verb (Add / Document / Update / Remove / Define / Require).
  - Empty string is acceptable only when status is Compliant. For Partial or Gap the field must not be empty.
  - Do not re-list missingControls here — recommendations explain HOW to close them."""


# Truncation guidance block.
def truncation_guidance_block() -> str:
    """
    Truncation-aware guidance. Include this whenever the document may have been cut
    to ``MAX_DOCUMENT_CHARS``. Tells the model how to handle requirements whose
    evidence may lie past the truncation point.
    """
    return """IF THE DOCUMENT IS TRUNCATED (look for "[Document truncated for length.]" at the end):
  - The text you see is only the beginning of a larger document. Absence of a verbatim quote may simply mean the topic is addressed after the cut-off.
  - For any requirement where the VISIBLE text mentions the topic (e.g. the table of contents, a section heading, or a related phrase) but contains no full verbatim quote, prefer Partial over Gap.
  - Only use Gap when the visible text is plainly unrelated to the requirement's domain."""

