"""
Egyptian legal/regulatory gap analysis.

Compares an uploaded policy or procedure document against a FIXED set of
Egyptian laws, regulations and national cybersecurity guidance. Unlike
`policy_gap.py`, the caller does NOT choose the frameworks — the model
always assesses against the same six sources.

Reused from `policy_gap.py`:
 - text extraction and normalization (_normalize_extracted_text, extract_text_from_content)
 - temperature (0.1), top_p (1.0), context/max-output tokens used by the API layer
 - the JSON response schema and parser (parse_gaps_from_response)
 - AnalyzedPolicyDocument persistence model
"""
from __future__ import annotations

import json
from typing import Any

from policy_gap import (
    MAX_DOCUMENT_CHARS,
    _normalize_extracted_text,
    _truncate_for_prompt,
)
from prompt_blocks import (
    compliant_checklist_block,
    planned_future_rule_block,
    recommendations_guidance_block,
    severity_guidance_block,
    truncation_guidance_block,
)


# ---------------------------------------------------------------------------
# Fixed list of Egyptian legal/regulatory sources and their requirement IDs.
# The model must emit exactly one JSON object per ID below, in this order.
# ---------------------------------------------------------------------------

EGYPTIAN_LEGAL_FRAMEWORKS: list[str] = [
    "Egyptian Data Protection Law (Law 151/2020)",
    "Egyptian Central Bank and Banking Sector Law (Law 194/2020)",
    "CBE Cybersecurity Framework",
    "FRA Cybersecurity Regulations",
    "NTRA Security Standards",
    "EG-CERT Guidelines",
]

# Descriptions shown to the model so it can ground its assessment.
EGYPTIAN_LEGAL_SOURCE_DESCRIPTIONS: dict[str, str] = {
    "Egyptian Data Protection Law (Law 151/2020)": (
        "Egypt's comprehensive Personal Data Protection Law (issued 2020, effective 2021). "
        "Governs the processing of personal data by controllers and processors operating in Egypt "
        "or processing data of Egyptian data subjects. Establishes the Egyptian Personal Data "
        "Protection Center (PDPC), a consent-based legal basis for processing, data subject rights, "
        "breach notification, cross-border transfer rules, and administrative/criminal penalties."
    ),
    "Egyptian Central Bank and Banking Sector Law (Law 194/2020)": (
        "The 2020 Central Bank of Egypt (CBE) and Banking Sector Law. Covers prudential supervision "
        "of banks and payment service providers, banking secrecy, electronic payment systems, "
        "technology governance obligations, operational resilience, AML/KYC, and CBE's authority to "
        "issue binding instructions on risk and cybersecurity."
    ),
    "CBE Cybersecurity Framework": (
        "Binding CBE cybersecurity framework for banks and payment service providers in Egypt. "
        "Requires an ISMS, a board-approved cyber risk strategy, a CISO, identity and access "
        "management, data protection, secure software development, threat and vulnerability "
        "management, continuous monitoring, incident response, third-party risk management, "
        "business continuity/DR, security awareness, and periodic independent audit."
    ),
    "FRA Cybersecurity Regulations": (
        "Financial Regulatory Authority (FRA) cybersecurity regulations for non-banking financial "
        "institutions in Egypt (insurance, capital markets, mortgage, microfinance, leasing, "
        "factoring, consumer finance, fintech). Requires a cybersecurity governance structure, "
        "risk-based controls, incident management, mandatory incident reporting to FRA, "
        "third-party risk controls, customer data protection, and periodic assessments/audits."
    ),
    "NTRA Security Standards": (
        "National Telecommunications Regulatory Authority (NTRA) security obligations applicable to "
        "telecom licensees and operators of telecommunications/information infrastructure in Egypt. "
        "Covers network security, lawful interception, protection of subscriber/CPNI data, service "
        "continuity, critical infrastructure protection, and incident reporting to NTRA."
    ),
    "EG-CERT Guidelines": (
        "Egyptian Computer Emergency Readiness Team (EG-CERT) national cybersecurity guidelines. "
        "Sets expectations for incident response procedures, coordinated reporting of cyber "
        "incidents to EG-CERT, threat intelligence sharing, technical safeguards (patching, "
        "hardening, logging, backup), and periodic vulnerability assessments."
    ),
}

# Explicit requirement IDs per framework, in first-to-last output order.
# These IDs are what the model must echo in the "requirement" field of each JSON object.
EGYPTIAN_LEGAL_REQUIREMENT_IDS: dict[str, list[str]] = {
    "Egyptian Data Protection Law (Law 151/2020)": [
        "Law 151/2020 Art.2 Scope & definitions",
        "Law 151/2020 Art.3 Lawful processing principles",
        "Law 151/2020 Art.4 Consent of data subject",
        "Law 151/2020 Art.12 Data subject rights (access, rectification, erasure, objection)",
        "Law 151/2020 Art.14 Controller/processor obligations",
        "Law 151/2020 Art.17 Data breach notification to PDPC and data subjects",
        "Law 151/2020 Art.20 Cross-border transfer rules & PDPC authorization",
        "Law 151/2020 Art.22 Technical & organizational security measures",
        "Law 151/2020 Art.23 Data Protection Officer (DPO) appointment & duties",
        "Law 151/2020 Art.35 Registration / licensing with PDPC",
        "Law 151/2020 Art.41 Automated decision-making & profiling safeguards",
        "Law 151/2020 Art.42 Processing of children's personal data",
    ],
    "Egyptian Central Bank and Banking Sector Law (Law 194/2020)": [
        "Law 194/2020 Art.116 Banking secrecy & confidentiality of customer data",
        "Law 194/2020 Art.126 Electronic payment systems & fintech licensing",
        "Law 194/2020 Art.141 Enterprise risk management framework",
        "Law 194/2020 Art.190 AML/CFT & KYC controls",
        "Law 194/2020 Art.206 Technology & cybersecurity governance",
        "Law 194/2020 Art.224 Operational resilience & outsourcing oversight",
        "Law 194/2020 Art.240 Business continuity & disaster recovery",
    ],
    "CBE Cybersecurity Framework": [
        "CBE CSF GOV-1 Board-approved cybersecurity strategy & policy",
        "CBE CSF GOV-2 Appointment of CISO and cyber risk committee",
        "CBE CSF IAM-1 Identity, access & privileged account management",
        "CBE CSF DP-1 Data classification & protection (at rest / in transit)",
        "CBE CSF VUL-1 Vulnerability, patch & secure configuration management",
        "CBE CSF SDL-1 Secure software development lifecycle",
        "CBE CSF MON-1 Security monitoring, logging & SIEM",
        "CBE CSF IR-1 Incident response plan, testing & reporting to CBE",
        "CBE CSF BCP-1 Business continuity & disaster recovery testing",
        "CBE CSF TPR-1 Third-party / outsourcing cyber risk management",
        "CBE CSF AWR-1 Security awareness & training program",
        "CBE CSF AUD-1 Independent cybersecurity audit & assurance",
    ],
    "FRA Cybersecurity Regulations": [
        "FRA CSR GOV-1 Cybersecurity governance & accountable officer",
        "FRA CSR RISK-1 Cyber risk assessment methodology",
        "FRA CSR DP-1 Protection of customer & financial data",
        "FRA CSR ACC-1 Access control for financial systems",
        "FRA CSR IR-1 Incident management & mandatory reporting to FRA",
        "FRA CSR TPR-1 Third-party / cloud service provider controls",
        "FRA CSR AUD-1 Periodic assessment, penetration testing & audit",
        "FRA CSR BCP-1 Business continuity for financial services",
    ],
    "NTRA Security Standards": [
        "NTRA SS NET-1 Network & infrastructure security baseline",
        "NTRA SS LI-1 Lawful interception capability & safeguards",
        "NTRA SS SUB-1 Subscriber data & CPNI protection",
        "NTRA SS CIP-1 Critical telecom infrastructure protection",
        "NTRA SS CON-1 Service continuity & resilience",
        "NTRA SS IR-1 Incident reporting to NTRA",
    ],
    "EG-CERT Guidelines": [
        "EG-CERT IR-1 Documented incident response procedure",
        "EG-CERT REP-1 Coordinated incident reporting to EG-CERT",
        "EG-CERT TI-1 Threat intelligence ingestion & sharing",
        "EG-CERT HARD-1 System hardening, patching & logging baseline",
        "EG-CERT BKP-1 Backup, restore & ransomware readiness",
        "EG-CERT VA-1 Periodic vulnerability assessment",
    ],
}


# Get egyptian legal requirement ids.
def get_egyptian_legal_requirement_ids() -> list[str]:
    """Flat, ordered list of all Egyptian-legal requirement IDs (first-to-last)."""
    ids: list[str] = []
    for fw in EGYPTIAN_LEGAL_FRAMEWORKS:
        ids.extend(EGYPTIAN_LEGAL_REQUIREMENT_IDS.get(fw, []))
    return ids


# Framework for requirement.
def _framework_for_requirement(requirement_id: str) -> str:
    """Return which framework a requirement ID belongs to."""
    for fw, ids in EGYPTIAN_LEGAL_REQUIREMENT_IDS.items():
        if requirement_id in ids:
            return fw
    return EGYPTIAN_LEGAL_FRAMEWORKS[0]


# Legal sources block.
def _legal_sources_block() -> str:
    """Multi-line block listing each source + description (sent to the model)."""
    lines: list[str] = []
    for i, fw in enumerate(EGYPTIAN_LEGAL_FRAMEWORKS, 1):
        desc = EGYPTIAN_LEGAL_SOURCE_DESCRIPTIONS[fw]
        lines.append(f"{i}. {fw}\n   {desc}")
    return "\n".join(lines)


# Requirements catalog block.
def _requirements_catalog_block() -> str:
    """Per-framework bulleted catalog of the exact IDs the model must output."""
    lines: list[str] = []
    for fw in EGYPTIAN_LEGAL_FRAMEWORKS:
        ids = EGYPTIAN_LEGAL_REQUIREMENT_IDS.get(fw, [])
        lines.append(f"• {fw} ({len(ids)} requirements):")
        for rid in ids:
            lines.append(f"    - {rid}")
    return "\n".join(lines)


# Build egyptian legal prompt system and input.
def build_egyptian_legal_prompt_system_and_input(
    document_text: str,
    document_name: str | None = None,
    previous_gaps: list[dict[str, Any]] | None = None,
) -> tuple[str, str, str]:
    """
    Build (system_prompt, user_input, response_prefix) for an Egyptian-legal
    compliance assessment.

    Output schema is identical to `policy_gap.build_gap_prompt_system_and_input`
    so the existing `parse_gaps_from_response` and UI/table code can be reused
    without changes.
    """
    normalized = _normalize_extracted_text(document_text) if document_text else ""
    truncated = _truncate_for_prompt(normalized, MAX_DOCUMENT_CHARS)

    ids = get_egyptian_legal_requirement_ids()
    requirements_count = len(ids)
    requirements_text = ", ".join(ids)
    first_id = ids[0]
    last_id = ids[-1]
    first_framework = _framework_for_requirement(first_id)
    per_framework_counts = "; ".join(
        f"{fw}: {len(EGYPTIAN_LEGAL_REQUIREMENT_IDS.get(fw, []))} requirements"
        for fw in EGYPTIAN_LEGAL_FRAMEWORKS
    )
    count_breakdown = f"{per_framework_counts}. TOTAL: {requirements_count} objects."

    policy_val = (document_name or "Policy Document").replace("\\", "\\\\").replace('"', '\\"')
    first_req_escaped = first_id.replace("\\", "\\\\").replace('"', '\\"')
    first_fw_escaped = first_framework.replace("\\", "\\\\").replace('"', '\\"')
    response_prefix = (
        f'[ {{"policy": "{policy_val}", "framework": "{first_fw_escaped}", '
        f'"requirement": "{first_req_escaped}", "status": "'
    )

    previous_block = ""
    if previous_gaps and len(previous_gaps) <= 500:
        by_status = {"Compliant": 0, "Partial": 0, "Gap": 0}
        for g in previous_gaps:
            s = (g.get("status") or "Gap").strip() or "Gap"
            if s in by_status:
                by_status[s] += 1
        c, p, gap_n = by_status["Compliant"], by_status["Partial"], by_status["Gap"]
        if c + p + gap_n > 0:
            previous_block = (
                "\nNOTE: This document was previously assessed with "
                f"Compliant={c}, Partial={p}, Gap={gap_n}. Keep your new JSON "
                "array consistent with those counts where the document content "
                "is unchanged.\n"
            )

    sources_block = _legal_sources_block()
    catalog_block = _requirements_catalog_block()

    system_prompt = f"""You are an Egyptian legal and regulatory compliance assessor. You help organizations in Egypt evaluate whether their internal policy or procedure document satisfies the obligations imposed by six specific Egyptian legal and regulatory sources, listed below. Your reply MUST be ONLY a JSON array — no explanation, no markdown, no preamble, no trailing text.

=== AUTHORITATIVE SOURCES (always assess against ALL six) ===
{sources_block}

=== REQUIREMENTS CATALOG (use these exact IDs in "requirement") ===
{catalog_block}

=== HOW TO CLASSIFY EACH REQUIREMENT ===

{compliant_checklist_block("Egyptian legal requirement")}

PARTIAL — Use when:
  - The document partly addresses the requirement but something is missing, OR
  - The document says the control is planned / under review / in development / to be formalized / next quarter / will be / being phased out, OR
  - You have only a vague or incomplete reference to the obligation.
  You MUST set missingControls to at least one concrete item that is missing or not yet in place.

GAP — Use when:
  - There is no relevant content in the document for this requirement, OR
  - The document does not address the Egyptian legal obligation at all.
  You MUST set missingControls to at least one concrete item.

{planned_future_rule_block()}

{severity_guidance_block()}

{recommendations_guidance_block()}

{truncation_guidance_block()}

DEFAULT: When in doubt → Partial or Gap. Do NOT default to Compliant. An Egyptian policy document that is silent on a specific Law 151 article, CBE framework control, FRA regulation, NTRA standard, or EG-CERT guideline is a Gap for that requirement.

=== OUTPUT FORMAT ===
- Reply = ONE JSON array: [ {{ object1 }}, {{ object2 }}, ... ]. Each element is a JSON object with CURLY BRACES {{ }}.
- Every object MUST have all seven keys: policy, framework, requirement, status, severity, missingControls, recommendations.
- "policy": set to exactly "{document_name or 'Policy Document'}" in every object.
- "framework": one of the six sources listed above, exactly as written.
- "requirement": the exact ID string from the requirements catalog for that position.
- "status": one of Compliant / Partial / Gap.
- "severity": one of High / Medium / Low (High for anything that creates a direct legal exposure under Egyptian law, e.g. Law 151 breach-notification, CBE incident reporting, AML/KYC, lawful interception, customer data protection).
- "missingControls": array of strings; empty ONLY when status is Compliant.
- "recommendations": a single concise string explaining what to add or change to satisfy the specific Egyptian obligation.

=== ONE WORKED EXAMPLE (illustrative — do NOT copy values) ===
Requirement: "Law 151/2020 Art.17 Data breach notification to PDPC and data subjects" (illustrative).
Document excerpt: "If a breach of personal data occurs, the Data Protection Officer will notify affected individuals within 72 hours by email and SMS."
Correct row:
{{"policy": "{document_name or 'Policy Document'}", "framework": "Egyptian Data Protection Law (Law 151/2020)", "requirement": "Law 151/2020 Art.17 Data breach notification to PDPC and data subjects", "status": "Compliant", "severity": "High", "missingControls": [], "recommendations": ""}}
Second example (Partial row):
{{"policy": "{document_name or 'Policy Document'}", "framework": "CBE Cybersecurity Framework", "requirement": "CBE CSF GOV-1 Board-approved cybersecurity strategy & policy", "status": "Partial", "severity": "Medium", "missingControls": ["Policy references cybersecurity governance but no board-approved strategy document is cited."], "recommendations": "Document and reference a board-approved cybersecurity strategy in the policy."}}

=== SCOPE ===
- Output exactly {requirements_count} objects. {count_breakdown}
- Order: first object for "{first_id}", last object for "{last_id}". Follow the catalog order strictly, grouped by framework.
- Assess the ENTIRE document text below; use ONLY that document.
{previous_block}
Output: ONE JSON array only. Total {requirements_count} objects. If the document is empty or clearly unrelated to Egyptian operations, still output all {requirements_count} objects with status Gap and a missingControls array explaining what is required under that Egyptian source."""

    user_input = f"""EGYPTIAN LEGAL SOURCES (fixed — assess against all six):
{", ".join(EGYPTIAN_LEGAL_FRAMEWORKS)}

OUTPUT COUNT: {count_breakdown}
ORDER: First object must be for "{first_id}", last object for "{last_id}". Follow the catalog order exactly (group by framework as listed in the system prompt).

Policy name to use in every "policy" field: {document_name or 'Policy Document'}

Requirement IDs in order (one object each) — use these exact strings in the "requirement" field: {requirements_text}

CRITICAL: Every object MUST have "policy", "framework", and "requirement" filled from the catalog. Object 1 → requirement = "{first_id}"; object 2 → next ID; etc. Do not omit any framework.

Assess the ENTIRE document below against every Egyptian legal requirement above. For each requirement, apply the COMPLIANT checklist from the system prompt: Compliant ONLY when all three conditions are met; otherwise Partial or Gap. "Planned", "under review", "in development", "next quarter", "will be" → always Partial or Gap. Your response must contain exactly {requirements_count} objects in the order above.

DOCUMENT (assess this complete text):
---
{truncated}
---

Do NOT default to Compliant. Complete the first object below (choose status from the document), then add the rest. Exactly {requirements_count} objects. Output now — complete the line below:

{response_prefix}"""

    return (system_prompt, user_input, response_prefix)


# Build egyptian legal validation prompt system and input.
def build_egyptian_legal_validation_prompt_system_and_input(
    document_text: str,
    first_pass_gaps: list[dict[str, Any]],
    document_name: str | None = None,
) -> tuple[str, str, str]:
    """Second-pass validator for the Egyptian-legal assessment. Same schema as primary."""
    normalized = _normalize_extracted_text(document_text) if document_text else ""
    truncated = _truncate_for_prompt(normalized, MAX_DOCUMENT_CHARS)

    ids = get_egyptian_legal_requirement_ids()
    requirements_count = len(ids)
    requirements_text = ", ".join(ids)
    first_id = ids[0]
    last_id = ids[-1]
    first_framework = _framework_for_requirement(first_id)
    per_framework_counts = "; ".join(
        f"{fw}: {len(EGYPTIAN_LEGAL_REQUIREMENT_IDS.get(fw, []))} requirements"
        for fw in EGYPTIAN_LEGAL_FRAMEWORKS
    )
    count_breakdown = f"{per_framework_counts}. TOTAL: {requirements_count} objects."

    policy_val = (document_name or "Policy Document").replace("\\", "\\\\").replace('"', '\\"')
    first_req_escaped = first_id.replace("\\", "\\\\").replace('"', '\\"')
    first_fw_escaped = first_framework.replace("\\", "\\\\").replace('"', '\\"')
    response_prefix = (
        f'[ {{"policy": "{policy_val}", "framework": "{first_fw_escaped}", '
        f'"requirement": "{first_req_escaped}", "status": "'
    )

    first_json = json.dumps(first_pass_gaps, ensure_ascii=False, indent=2)
    max_json = 60000
    if len(first_json) > max_json:
        first_json = first_json[:max_json] + "\n\n[First-pass JSON truncated for length.]"

    system_prompt = f"""You are an independent Egyptian legal/regulatory compliance validator. Another model produced FIRST_PASS_JSON below from the same policy document, assessed against the six fixed Egyptian legal sources.
Your job: verify each requirement against the DOCUMENT and FIRST_PASS_JSON. Correct any wrong status, severity, missingControls, or recommendations.
Your reply must be ONLY a JSON array — no markdown, no preamble — same shape as the primary assessor.

=== STRICT COMPLIANT RULES (enforce these on every row) ===

{compliant_checklist_block("Egyptian legal requirement")}

{planned_future_rule_block()}

RULES (non-negotiable):
- Output exactly {requirements_count} objects in the same order; requirement IDs must match: {requirements_text}
- Same seven keys per object as the primary pass: policy, framework, requirement, status, severity, missingControls, recommendations.
- Use the DOCUMENT as source of truth. If the first pass was too lenient (e.g. Compliant without satisfying the three-point Compliant checklist), lower status to Partial or Gap.
- If the first pass was Partial or Gap, do NOT relabel as Compliant unless the document fully satisfies the three-point Compliant checklist above.
- Preserve severity and recommendations from the first pass when they look correct. Only change them when the document and first pass together show they are wrong.
- Framework per object must be one of: {", ".join(EGYPTIAN_LEGAL_FRAMEWORKS)}.

{truncation_guidance_block()}

Output: ONE JSON array only. Total {requirements_count} objects. First = {first_id}, last = {last_id}."""

    user_input = f"""EGYPTIAN LEGAL SOURCES (fixed): {", ".join(EGYPTIAN_LEGAL_FRAMEWORKS)}
OUTPUT COUNT: {count_breakdown}
ORDER: First object for "{first_id}", last for "{last_id}".
Policy name to use in every "policy" field: {document_name or 'Policy Document'}

Requirement IDs in order: {requirements_text}

DOCUMENT (excerpt):
---
{truncated}
---

FIRST_PASS_JSON (validate and correct each row):
{first_json}

Output a corrected JSON array with exactly {requirements_count} objects, same requirement order, curly-brace objects with all seven keys. Complete the first object starting from the line below:

{response_prefix}"""

    return (system_prompt, user_input, response_prefix)

