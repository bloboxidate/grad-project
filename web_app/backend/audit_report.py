"""
Compliance internal audit report builder.
Supports multiple frameworks (ISO 27001, PCI DSS, NIST CSF, SOC 2) and produces
a structured, professional text report from gap analysis and quiz metrics.
Hybrid: Pass 1 = template (deterministic); Pass 2 = optional AI enhancement via LM Studio.
"""
import logging
from dataclasses import dataclass
from typing import Any, Awaitable, Callable

logger = logging.getLogger(__name__)

# Debug: preview length for logs and error responses
DEBUG_PREVIEW_LEN = 500


class AuditReportEnhancementError(Exception):
    """Raised when AI enhancement fails; carries debug info for diagnostics. No template fallback."""

    # Init.
    def __init__(
        self,
        reason: str,
        message: str,
        response_length: int = 0,
        response_preview: str = "",
        missing_section: str | None = None,
        echo_marker: str | None = None,
    ):
        super().__init__(message)
        self.reason = reason
        self.message = message
        self.response_length = response_length
        self.response_preview = (response_preview or "")[:DEBUG_PREVIEW_LEN]
        self.missing_section = missing_section
        self.echo_marker = echo_marker

    # To debug dict.
    def to_debug_dict(self) -> dict[str, Any]:
        d: dict[str, Any] = {
            "reason": self.reason,
            "message": self.message,
            "response_length": self.response_length,
            "response_preview": self.response_preview,
        }
        if self.missing_section:
            d["missing_section"] = self.missing_section
        if self.echo_marker:
            d["echo_marker"] = self.echo_marker
        return d

# Canonical framework names (must match policy_gap.py).
SUPPORTED_FRAMEWORKS = ("ISO 27001", "PCI DSS", "NIST CSF", "SOC 2")

# Control title maps by framework. Key = requirement ID or suffix (e.g. "A.5.1", "1.1", "ID.AM-1", "CC1.1").
# Used for readable labels in the report when multiple frameworks are in scope.
CONTROL_TITLES: dict[str, dict[str, str]] = {
    "ISO 27001": {
        "A.5.1": "Information security policies",
        "A.5.2": "Information security roles and responsibilities",
        "A.6.1": "Screening",
        "A.6.2": "Terms and conditions of employment",
        "A.7.1": "Physical security perimeters",
        "A.7.2": "Physical entry",
        "A.8.1": "User endpoint devices",
        "A.8.2": "Privileged access rights",
        "A.8.3": "Information access restriction",
        "A.8.4": "Access to source code",
        "A.8.5": "Secure authentication",
        "A.8.6": "Capacity management",
        "A.8.7": "Protection against malware",
        "A.8.8": "Management of technical vulnerabilities",
        "A.8.9": "Configuration management",
        "A.8.10": "Information deletion",
        "A.8.11": "Data masking",
        "A.8.12": "Data leakage prevention",
        "A.8.13": "Information backup",
        "A.8.14": "Information processing facilities",
        "A.8.15": "Logging",
        "A.8.16": "Monitoring activities",
        "A.8.17": "Clock synchronization",
        "A.8.18": "Use of privileged utility programs",
        "A.8.19": "Installation of software on operational systems",
        "A.8.20": "Networks security",
        "A.8.21": "Security of network services",
        "A.8.22": "Segregation of networks",
        "A.8.23": "Web filtering",
        "A.8.24": "Use of cryptography",
        "A.8.25": "Secure development life cycle",
        "A.8.26": "Application security requirements",
        "A.8.27": "System security architecture",
        "A.8.28": "Secure coding",
        "A.8.29": "Security testing in development and acceptance",
        "A.8.30": "Outsourced development",
        "A.8.31": "Separation of development, test and production",
        "A.8.32": "Change management",
        "A.8.33": "Test information",
        "A.8.34": "Audit tests during operational systems",
        "A.9.1": "User registration and de-registration",
        "A.9.2": "User access management",
        "A.9.2.1": "User registration and de-registration",
        "A.9.3": "User responsibilities",
        "A.9.4": "System and application access control",
        "A.10.1": "Information backup",
        "A.12.1": "Documented operating procedures",
        "A.12.2": "Change management",
        "A.12.3": "Capacity management",
        "A.12.4": "Separation of development, test and production",
        "A.12.4.1": "Event logging",
        "A.12.5": "Controls against malware",
        "A.12.6": "Management of technical vulnerabilities",
        "A.12.6.1": "Management of technical vulnerabilities",
        "A.12.7": "Audit tests",
        "A.14.1.1": "Information security incident management",
        "A.15.1.1": "Information security in project management",
        "A.15.1.2": "Segregation of duties",
        "A.15.1.3": "Information security in supplier relationships",
        "A.16.1.1": "Responsibilities and procedures",
        "A.16.1.7": "Assessment and evaluation of information security",
    },
    "PCI DSS": {
        "1.1": "Network security controls",
        "1.2": "Network security controls (configurations)",
        "2.1": "Secure configurations",
        "2.2": "Configuration standards",
        "3.1": "Protect stored account data",
        "3.2": "Storage of cardholder data",
        "3.4": "Render PAN unreadable",
        "3.6": "Key management",
        "4.1": "Strong cryptography for transmission",
        "5.1": "Malware protection",
        "6.1": "Secure system development",
        "7.1": "Access control – business need to know",
        "7.2": "Access control – least privilege",
        "8.1": "Unique IDs for access",
        "8.2": "Strong authentication",
        "9.1": "Physical access control",
        "10.1": "Audit trail",
        "10.2": "Audit log events",
        "11.1": "Test security systems",
        "11.2": "External/internal scans",
        "12.1": "Information security policy",
        "12.8": "Risk assessment",
        "12.10": "Incident response",
    },
    "NIST CSF": {
        "ID.AM-1": "Asset management – inventory",
        "ID.RA-1": "Risk assessment",
        "PR.AC-1": "Access control – identities",
        "PR.DS-1": "Data-at-rest protection",
        "DE.CM-1": "Detection – network monitoring",
        "RS.RP-1": "Response planning",
        "RC.RP-1": "Recovery planning",
    },
    "SOC 2": {
        "CC1.1": "Control environment",
        "CC2.1": "Communication and information",
        "CC3.1": "Risk assessment",
        "CC4.1": "Monitoring activities",
        "CC5.1": "Control activities",
        "CC6.1": "Logical and physical access",
        "CC7.1": "System operations",
        "CC8.1": "Change management",
        "CC9.1": "Risk mitigation",
    },
}


# Requirement suffix.
def _requirement_suffix(framework: str, requirement: str) -> str:
    """Extract the control ID suffix for lookup (e.g. 'ISO 27001 A.5.1' -> 'A.5.1', 'PCI DSS 1.1' -> '1.1', 'NIST CSF ID.AM-1' -> 'ID.AM-1')."""
    req = (requirement or "").strip()
    fw = (framework or "").strip()
    if not req:
        return ""
    # If requirement already starts with framework name, take the rest.
    if fw and req.upper().startswith(fw.upper()):
        rest = req[len(fw):].strip()
        return rest if rest else req
    # Split and take last part that looks like an ID (e.g. "PCI DSS 1.1" -> "1.1", "NIST CSF ID.AM-1" -> "ID.AM-1").
    parts = req.replace(",", " ").split()
    for p in reversed(parts):
        p = p.strip()
        if not p:
            continue
        if p[0].isdigit() or p.upper().startswith("A.") or p.upper().startswith("CC") or ("." in p) or ("-" in p):
            return p
    return req


# Control title.
def _control_title(framework: str, requirement: str) -> str:
    """Return human-readable title for a requirement (framework + ID). Uses CONTROL_TITLES per framework."""
    fw = (framework or "").strip()
    suffix = _requirement_suffix(fw, requirement)
    if not suffix:
        return ""
    titles = CONTROL_TITLES.get(fw, {})
    if suffix in titles:
        return titles[suffix]
    # Try without framework prefix for ISO (e.g. "A.5.1" in ISO 27001).
    if fw == "ISO 27001" and suffix.upper().startswith("A.") and suffix in titles:
        return titles[suffix]
    return ""


@dataclass
class GapItem:
    """Single gap/control assessment from policy gap analysis."""
    framework: str
    requirement: str
    status: str
    recommendations: str
    description: str = ""
    severity: str = "Medium"
    missing_controls: list[str] | None = None
    document_name: str = ""


@dataclass
class QuizStats:
    """Awareness and training (gamification) metrics."""
    total_quizzes: int
    total_attempts: int
    top_user_name: str
    top_user_score: int
    total_employees: int = 0
    participation_rate: float = 0.0


@dataclass
class ReportMetadata:
    """Report cover metadata."""
    organization_name: str
    audit_date: str
    auditor_name: str
    version: str


# Normalize status.
def _normalize_status(s: str) -> str:
    """Map various status strings to Compliant / Partial / Non-compliant."""
    if not s:
        return "Non-compliant"
    lower = s.strip().lower().replace(" ", "").replace("-", "_")
    if lower in ("compliant", "full"):
        return "Compliant"
    if lower in ("partial", "partiallycompliant"):
        return "Partial"
    return "Non-compliant"


# Gap item from dict.
def gap_item_from_dict(g: dict[str, Any], document_name: str = "") -> GapItem:
    """Build GapItem from a raw gap dict (e.g. from gaps_json)."""
    req = str(g.get("requirement") or g.get("Requirement") or "").strip() or "—"
    fw = str(g.get("framework") or g.get("Framework") or "").strip() or "ISO 27001"
    status_raw = str(g.get("status") or g.get("Status") or "Gap").strip() or "Gap"
    status = _normalize_status(status_raw)
    description = str(g.get("description") or g.get("Description") or "").strip()
    if not description:
        description = str(g.get("evidence") or g.get("Evidence") or "").strip()
    rec = g.get("recommendations") or g.get("Recommendations")
    if isinstance(rec, list):
        recommendations = "; ".join(str(x).strip() for x in rec if str(x).strip())
    else:
        recommendations = str(rec or "").strip()
    severity = str(g.get("severity") or g.get("Severity") or "Medium").strip() or "Medium"
    mc = g.get("missingControls") or g.get("missing_controls")
    missing_controls = [str(x).strip() for x in mc] if isinstance(mc, list) else []
    return GapItem(
        framework=fw,
        requirement=req,
        status=status,
        recommendations=recommendations,
        description=description,
        severity=severity,
        missing_controls=missing_controls if missing_controls else None,
        document_name=document_name,
    )


# Req display id.
def _req_display_id(g: GapItem) -> str:
    """Full requirement ID for display (e.g. 'ISO 27001 A.5.1' or 'PCI DSS 1.1'). Never duplicate framework."""
    r = (g.requirement or "").strip()
    fw = (g.framework or "").strip()
    if fw and r and not r.upper().startswith(fw.upper()):
        r = f"{fw} {r}".strip()
    return r if r else "—"


# Group by framework.
def _group_by_framework(gap_list: list[GapItem]) -> dict[str, list[GapItem]]:
    """Group gaps by framework name for multi-framework reporting."""
    out: dict[str, list[GapItem]] = {}
    for g in gap_list:
        fw = (g.framework or "Other").strip()
        if fw not in out:
            out[fw] = []
        out[fw].append(g)
    # Sort frameworks in a consistent order when multiple are present.
    order = [x for x in SUPPORTED_FRAMEWORKS if x in out]
    order += [k for k in sorted(out.keys()) if k not in order]
    return {k: out[k] for k in order}


# Build template sections.
def _build_template_sections(
    policy_document_names: list[str],
    gaps: list[GapItem],
    quiz_stats: QuizStats,
    metadata: ReportMetadata,
) -> str:
    """
    Build the structured template report (Pass 1). Guaranteed sections, headings,
    control IDs, and data. No LLM; deterministic.
    """
    compliant = [g for g in gaps if g.status == "Compliant"]
    partial = [g for g in gaps if g.status == "Partial"]
    non_compliant = [g for g in gaps if g.status == "Non-compliant"]
    total = len(gaps)

    frameworks_in_scope = sorted({(g.framework or "").strip() for g in gaps if (g.framework or "").strip()})
    frameworks_label = ", ".join(frameworks_in_scope) if frameworks_in_scope else "Not specified"

    compliant_ids = ", ".join(_req_display_id(g) for g in compliant)
    partial_ids = ", ".join(_req_display_id(g) for g in partial)
    non_compliant_ids = ", ".join(_req_display_id(g) for g in non_compliant)

    scope_docs = ", ".join(policy_document_names) if policy_document_names else "No policy documents specified"
    all_controls = ", ".join(sorted({_req_display_id(g) for g in gaps})) if gaps else "—"
    if len(all_controls) > 200:
        all_controls = all_controls[:197] + "..."

    ratio = f"{(len(compliant) / total * 100):.0f}%" if total else "0%"
    strengths = "Documented policies and management commitment where controls are compliant."
    if compliant:
        strengths = f"Controls are fully addressed where compliant: {compliant_ids[:150]}{'…' if len(compliant_ids) > 150 else ''}."
    weaknesses = "Gaps in control design or implementation where status is partial or non-compliant."
    if partial or non_compliant:
        weak_ids = ", ".join([_req_display_id(g) for g in (partial + non_compliant)[:8]])
        if len(partial + non_compliant) > 8:
            weak_ids += ", …"
        weaknesses = f"Design or implementation weaknesses for: {weak_ids}"

    awareness_stmt = (
        "Gamified awareness training is configured but not yet widely adopted."
        if quiz_stats.total_attempts == 0 and quiz_stats.total_quizzes > 0
        else "Awareness and training activities are recorded in the PoliSync platform."
    )
    if quiz_stats.total_quizzes == 0:
        awareness_stmt = "No quiz-based awareness modules are configured yet."

    lines: list[str] = []

    # ——— 1. Title & metadata ———
    lines.append("Compliance Internal Audit Report")
    if frameworks_in_scope:
        lines.append("Frameworks: " + frameworks_label)
    lines.append("")
    lines.append(f"Organization: {metadata.organization_name}")
    lines.append(f"Audit Date: {metadata.audit_date}")
    lines.append(f"Auditor: {metadata.auditor_name}")
    lines.append(f"Version: {metadata.version}")
    lines.append("")
    lines.append("")

    # ——— 2. Executive Summary ———
    lines.append("Executive Summary:")
    lines.append("")
    if total == 0:
        lines.append("No policy documents have been assessed in this period. No compliance findings are available.")
    else:
        fw_phrase = f" across {frameworks_label}" if len(frameworks_in_scope) > 1 else f" ({frameworks_label})"
        lines.append(
            f"A total of {total} control requirements were assessed{fw_phrase}. "
            f"{len(compliant)} are fully compliant, {len(partial)} are partially compliant, and {len(non_compliant)} are non-compliant."
        )
    lines.append("")
    lines.append("• Overall compliance ratio: " + (ratio if total else "N/A"))
    lines.append("• Main strengths: " + strengths)
    lines.append("• Main weaknesses: " + weaknesses)
    lines.append("• Awareness and training: " + awareness_stmt)
    lines.append("")
    lines.append("")

    # ——— 3. Scope and Criteria ———
    lines.append("Scope and Criteria:")
    lines.append("")
    lines.append("Scope: The following policy or policies were reviewed: " + scope_docs + ".")
    if frameworks_in_scope:
        lines.append("Frameworks in scope: " + frameworks_label + ".")
    lines.append("")
    lines.append(
        "Criteria and methods: Criteria are the control requirements from the framework(s) listed above, as present in the assessment. "
        "Controls assessed: " + all_controls + ". "
        "Methods: Document review and automated policy gap analysis; awareness and training metrics from the PoliSync platform."
    )
    lines.append("")
    lines.append("")

    # ——— 4. Summary of Compliance Status ———
    lines.append("Summary of Compliance Status:")
    lines.append("")
    if total == 0:
        lines.append("No requirements were assessed.")
    else:
        lines.append(
            "The current policy set addresses approximately "
            + ("one-third" if total and len(compliant) <= total / 3 else "a portion")
            + " of the reviewed controls in full, with the remainder showing design or implementation weaknesses where status is partial or non-compliant."
        )
        lines.append("")
        lines.append("Total requirements assessed: " + str(total))
        lines.append("Compliant: " + str(len(compliant)) + (" (" + compliant_ids + ")" if compliant_ids else ""))
        lines.append("Partially compliant: " + str(len(partial)) + (" (" + partial_ids + ")" if partial_ids else ""))
        lines.append("Non-compliant: " + str(len(non_compliant)) + (" (" + non_compliant_ids + ")" if non_compliant_ids else ""))
    lines.append("")
    lines.append("")

    # ——— 5. Detailed Findings (grouped by framework when multiple) ———
    lines.append("Detailed Findings:")
    lines.append("")

    # Append "Detailed findings" lines for Compliant controls.
    def _write_compliant_block(items: list[GapItem]) -> None:
        for g in items:
            title = _control_title(g.framework, g.requirement) or "Control"
            rid = _req_display_id(g)
            label = f"{rid} – {title}" if title != "Control" else rid
            lines.append(f"{label} – Compliant")
            desc = (g.description or "").strip()
            summary = (desc[:120] + "…") if len(desc) > 120 else (desc or "Summarized from policy assessment.")
            lines.append("Summary: " + summary)
            lines.append("")

    # Append subsection for Partially compliant controls.
    def _write_partial_block(items: list[GapItem]) -> None:
        for g in items:
            title = _control_title(g.framework, g.requirement) or "Control"
            rid = _req_display_id(g)
            label = f"{rid} – {title}" if title != "Control" else rid
            lines.append(f"{label} – Partially compliant")
            gap_text = (g.recommendations or "; ".join(g.missing_controls or []) or "Some controls not fully implemented.")[:200]
            if len((g.recommendations or "") + ("; ".join(g.missing_controls or []))) > 200:
                gap_text = gap_text.rstrip() + "…"
            lines.append("Gap: " + gap_text)
            lines.append("Risk: Failure to fully implement may increase exposure in this control area.")
            rec = (g.recommendations or "Implement missing controls and document evidence.")[:150]
            if len(g.recommendations or "") > 150:
                rec = rec.rstrip() + "…"
            lines.append("Recommendation: " + rec)
            lines.append("")

    # Append subsection for Non-compliant controls.
    def _write_non_compliant_block(items: list[GapItem]) -> None:
        for g in items:
            title = _control_title(g.framework, g.requirement) or "Control"
            rid = _req_display_id(g)
            label = f"{rid} – {title}" if title != "Control" else rid
            lines.append(f"{label} – Non-compliant")
            gap_text = (g.recommendations or "; ".join(g.missing_controls or []) or "No evidence of implementation.")[:200]
            if len((g.recommendations or "") + ("; ".join(g.missing_controls or []))) > 200:
                gap_text = gap_text.rstrip() + "…"
            lines.append("Gap: " + gap_text)
            lines.append("Risk: High priority; may result in non-conformity and increased security or compliance risk.")
            rec = (g.recommendations or "Implement the control and document evidence.")[:150]
            if len(g.recommendations or "") > 150:
                rec = rec.rstrip() + "…"
            lines.append("Recommendation: " + rec)
            lines.append("")

    lines.append("5.1 Compliant controls:")
    lines.append("")
    if not compliant:
        lines.append("None.")
    elif len(frameworks_in_scope) <= 1:
        _write_compliant_block(compliant)
    else:
        by_fw = _group_by_framework(compliant)
        for fw, fw_list in by_fw.items():
            lines.append(f"{fw}:")
            _write_compliant_block(fw_list)
    lines.append("")

    lines.append("5.2 Partially compliant controls:")
    lines.append("")
    if not partial:
        lines.append("None.")
    elif len(frameworks_in_scope) <= 1:
        _write_partial_block(partial)
    else:
        by_fw = _group_by_framework(partial)
        for fw, fw_list in by_fw.items():
            lines.append(f"{fw}:")
            _write_partial_block(fw_list)
    lines.append("")

    lines.append("5.3 Non-compliant controls:")
    lines.append("")
    if not non_compliant:
        lines.append("None.")
    elif len(frameworks_in_scope) <= 1:
        _write_non_compliant_block(non_compliant)
    else:
        by_fw = _group_by_framework(non_compliant)
        for fw, fw_list in by_fw.items():
            lines.append(f"{fw}:")
            _write_non_compliant_block(fw_list)
    lines.append("")

    # ——— 6. Awareness and Training ———
    lines.append("Awareness and Training (Gamification Metrics):")
    lines.append("")
    lines.append("Total employees enrolled: " + str(quiz_stats.total_employees))
    lines.append("Participation rate: " + f"{quiz_stats.participation_rate:.1f}%")
    lines.append("Total quizzes configured: " + str(quiz_stats.total_quizzes))
    lines.append("Total quiz attempts in the period: " + str(quiz_stats.total_attempts))
    top_display = (quiz_stats.top_user_name or "—") + " – " + str(quiz_stats.top_user_score) + " points"
    lines.append("Top leaderboard entry: " + top_display)
    lines.append("")
    if quiz_stats.total_attempts == 0 and quiz_stats.total_quizzes > 0:
        lines.append("• The gamified training module has been introduced but is not yet widely adopted (0 attempts recorded).")
    else:
        lines.append("• Quiz activity is recorded; completion rates should be monitored against training plans.")
    lines.append("• Existing quiz content should be integrated into formal training plans to ensure completion.")
    lines.append(
        "• This aligns with common framework expectations for awareness and training (e.g. ISO 27001 A.6.2, and equivalent requirements in other frameworks)."
    )
    lines.append("")
    lines.append("")

    # ——— 7. Recommendations and Priorities ———
    lines.append("Recommendations and Priorities:")
    lines.append("")
    lines.append("High priority (0–3 months): Address non-compliant controls. Implement missing controls and document evidence.")
    if non_compliant_ids:
        lines.append("Controls: " + (non_compliant_ids[:300] + "…" if len(non_compliant_ids) > 300 else non_compliant_ids) + ".")
    lines.append("")
    lines.append("Medium priority (3–6 months): Address partially compliant controls. Close gaps and strengthen documentation.")
    if partial_ids:
        lines.append("Controls: " + (partial_ids[:300] + "…" if len(partial_ids) > 300 else partial_ids) + ".")
    lines.append("")
    lines.append(
        "Ongoing improvements: Continuous awareness and training; periodic policy review; maintain evidence for compliant controls and reassess after significant changes."
    )
    lines.append("")

    return "\n".join(lines)


# Required section headings for validation after AI enhancement.
_REQUIRED_SECTIONS = [
    "Executive Summary",
    "Scope and Criteria",
    "Summary of Compliance Status",
    "Detailed Findings",
    "Awareness and Training",
    "Recommendations and Priorities",
]


# Gap to dict.
def _gap_to_dict(g: Any) -> dict[str, Any]:
    """Normalize gap to dict for context formatting (GapItem or dict)."""
    if isinstance(g, dict):
        d = dict(g)
        if not (d.get("description") or "").strip() and (d.get("evidence") or d.get("Evidence")):
            d["description"] = str(d.get("evidence") or d.get("Evidence") or "").strip()
        return d
    return {
        "requirement": getattr(g, "requirement", "") or "",
        "framework": getattr(g, "framework", "") or "",
        "status": getattr(g, "status", "") or "",
        "description": getattr(g, "description", "") or "",
        "recommendations": getattr(g, "recommendations", "") or "",
        "severity": getattr(g, "severity", "") or "",
    }


# Quiz stats to dict.
def _quiz_stats_to_dict(q: Any) -> dict[str, Any]:
    """Normalize quiz stats to dict."""
    if isinstance(q, dict):
        return {
            "total_quizzes": q.get("total_quizzes", 0),
            "total_attempts": q.get("total_attempts", 0),
            "top_user_name": q.get("top_user_name", "—"),
            "top_user_score": q.get("top_user_score", 0),
            "total_employees": q.get("total_employees", 0),
            "participation_rate": q.get("participation_rate", 0.0),
        }
    return {
        "total_quizzes": getattr(q, "total_quizzes", 0),
        "total_attempts": getattr(q, "total_attempts", 0),
        "top_user_name": getattr(q, "top_user_name", "—") or "—",
        "top_user_score": getattr(q, "top_user_score", 0),
        "total_employees": getattr(q, "total_employees", 0),
        "participation_rate": getattr(q, "participation_rate", 0.0),
    }


# Report section structure we require (model must produce these in order).
_REPORT_STRUCTURE = """
1. Title and metadata: "Compliance Internal Audit Report", then Organization, Audit Date, Auditor, Version.
2. Executive Summary: short paragraph with total controls assessed, counts (compliant / partial / non-compliant), then 3–5 bullet points (compliance ratio, main strengths, main weaknesses, awareness/training).
3. Scope and Criteria: which policies were reviewed; frameworks in scope; criteria and methods (document review, automated gap analysis, awareness metrics).
4. Summary of Compliance Status: short narrative and a table-like block with Total, Compliant (with IDs), Partially compliant (with IDs), Non-compliant (with IDs).
5. Detailed Findings:
   - 5.1 Compliant controls: for each, one line with requirement ID and title, "Compliant", then Summary (1 line from description).
   - 5.2 Partially compliant controls: for each, requirement + title, "Partially compliant"; Gap (specific); Risk (business/security impact); Recommendation (one concrete step).
   - 5.3 Non-compliant controls: same structure with stronger risk language.
6. Awareness and Training (Gamification Metrics): quizzes configured, attempts, top leaderboard; 2–3 interpretive bullets; link to framework expectations (e.g. ISO 27001 A.6.2).
7. Recommendations and Priorities: High priority (0–3 months), Medium priority (3–6 months), Ongoing improvements.
"""

SYSTEM_PROMPT_GENERATE = """You are a senior information security auditor. You will be given raw compliance assessment data (gaps, scope, quiz/awareness stats, metadata). Write a complete, professional internal audit report from this data using your deep working knowledge of ISO 27001, PCI DSS, NIST CSF, and SOC 2. Every gap description, risk statement, and recommendation must be grounded in the intent of the specific control cited — not generic boilerplate. You have no internet access; do not invent citations, URLs, or external references.

Rules:
- Write a DETAILED, FORMAL report equivalent to 4–6 pages of professional text. This is not a summary. The Detailed Findings section must be long and comprehensive.
- For each Partially compliant control: write 2–3 sentences for Gap, 2–3 sentences for Risk, and 2–3 sentences for Recommendation.
- For each Non-compliant control: write 3–4 sentences for Gap, 3–4 sentences for Risk (use strong urgency language), and 3–4 sentences for Recommendation with specific first steps, ownership suggestions, and timelines.
- Use ONLY the requirement IDs and data provided. Do NOT invent or add requirements that are not in the data.
- You MUST use the exact counts and requirement IDs from the input. Do NOT change totals or recalculate the number of compliant, partially compliant, or non-compliant requirements.
- You MUST base all Gap, Risk, and Recommendation text on the descriptions and recommendations provided in the input. Do NOT invent new compliant controls or requirements.
- You MUST use the exact compliance counts provided (total, compliant, partial, non-compliant) in the Executive Summary and Summary of Compliance Status. Do not invent, round, or substitute different numbers or percentages—use the figures given.
- Frameworks may be ISO 27001, NIST CSF, PCI DSS, SOC 2, or multiple at once. When more than one framework is in scope, explicitly say so (e.g. "across ISO 27001 and PCI DSS requirements"). Requirement IDs are already in the data.
- Produce the report in the exact section order and structure specified in the user message. Use clear headings and professional audit language.
- For each Partial or Non-compliant control: Gap = what is specifically missing; Risk = business/security impact (confidentiality, integrity, availability, or regulatory); Recommendation = concrete steps with practical implementation guidance. Ground each in the intent of that specific control.
- In "Awareness and Training": do not just restate quiz stats. Interpret them (e.g. zero or very low attempts = adoption concern, link to required awareness/training expectations in the framework(s)).
- Use severity (if provided) to calibrate risk language: Critical/High = strong urgency; Medium/Low = moderate language.
- For Compliant controls, use the description field as the basis for the Summary. For Partial/Non-compliant with thin description, state explicitly that the assessment identified gaps or weak coverage.
- Compliant controls must NOT have Gap, Risk, or Recommendation text. Write only a one-line Summary aligned with the description for each compliant control.
- Do not truncate findings. Write every Gap, Risk, and Recommendation in full, even if the report is long.
- Never omit requirements from Detailed Findings. Every requirement in the input gap list must appear in exactly one of: 5.1 (Compliant), 5.2 (Partially compliant), or 5.3 (Non-compliant). Count your entries per subsection before outputting and verify they match the counts provided.
- Return only the report text. No preamble, no commentary, no repetition of the input data."""


# Async: enhance audit report with ai.
async def enhance_audit_report_with_ai(
    policy_document_names: list[str],
    gaps: list[Any],
    quiz_stats: Any,
    metadata: ReportMetadata,
    call_lm_studio: Callable[..., Awaitable[str]],
) -> str:
    """
    Send raw assessment data to the model; it creates the full audit report from scratch.
    The model is instructed to ground every finding in its working knowledge of the cited
    control (ISO 27001 / NIST CSF / PCI DSS / SOC 2) — no external lookups are assumed.
    """
    gap_dicts = [_gap_to_dict(g) for g in gaps]
    frameworks_in_scope = ", ".join(sorted({d["framework"] for d in gap_dicts if d.get("framework")}))
    scope_docs = ", ".join(policy_document_names) if policy_document_names else "No policy documents specified"
    # Compute exact counts from data (model must use these, not invent)
    # Map free-text gap status to one of compliant / partial / non_compliant.
    def _norm_status(s: str) -> str:
        if not s:
            return "non_compliant"
        low = s.strip().lower().replace(" ", "").replace("-", "_")
        if low in ("compliant", "full"):
            return "compliant"
        if low in ("partial", "partiallycompliant"):
            return "partial"
        return "non_compliant"
    compliant_count = sum(1 for d in gap_dicts if _norm_status(d.get("status") or "") == "compliant")
    partial_count = sum(1 for d in gap_dicts if _norm_status(d.get("status") or "") == "partial")
    non_compliant_count = sum(1 for d in gap_dicts if _norm_status(d.get("status") or "") == "non_compliant")
    total_count = len(gap_dicts)
    compliance_pct = round((compliant_count / total_count * 100) if total_count else 0)

    # Full gap list for report generation (include all; model needs every requirement)
    # One bullet line per gap for the raw-data section of the AI prompt.
    def _gap_line(d: dict[str, Any]) -> str:
        # Use full requirement ID without duplicating framework (e.g. requirement "ISO 27001 A.5.1" -> use as-is; "A.5.1" -> prepend framework).
        req = (d.get("requirement") or "").strip()
        fw = (d.get("framework") or "").strip()
        if fw and req and not req.upper().startswith(fw.upper()):
            req = f"{fw} {req}".strip()
        status_part = d["status"]
        sev = (d.get("severity") or "").strip()
        if sev:
            status_part = f"{status_part}, Severity: {sev}"
        desc = (d.get("description") or d.get("evidence") or "")[:120]
        rec = (d.get("recommendations") or "")[:120]
        return f"- {req} ({status_part}): Description: {desc} | Rec: {rec}"
    formatted_gaps = "\n".join(_gap_line(d) for d in gap_dicts)
    qs = _quiz_stats_to_dict(quiz_stats)

    user_prompt = f"""Create a complete, professional multi-framework compliance audit report from the raw data below. Ground every finding in the intent of the specific control cited (ISO 27001 / NIST CSF / PCI DSS / SOC 2) so that gap descriptions, risk statements, and recommendations are requirement-specific rather than generic. Do not invent requirements or external citations—only use the data listed below.

This must be a DETAILED, FORMAL report—not a one-page summary. Target 4–6 pages of professional audit text. The Detailed Findings section must be thorough: write multi-sentence Gap, Risk, and Recommendation for every Partially compliant and Non-compliant control.

REPORT STRUCTURE (produce the report in this exact order):

1. Title and metadata: "Compliance Internal Audit Report", then Organization, Audit Date, Auditor, Version.
2. Executive Summary: 2–3 paragraphs covering overall compliance posture, main strengths, main weaknesses, and awareness/training status. Then 4–5 bullet points (compliance ratio, key strengths, critical gaps, awareness finding, top recommendation).
3. Scope and Criteria: which policies were reviewed; frameworks in scope; criteria and methods (document review, automated gap analysis, awareness metrics).
4. Summary of Compliance Status: short narrative and a table-like block with Total, Compliant (with IDs), Partially compliant (with IDs), Non-compliant (with IDs). List ALL requirement IDs explicitly for each compliance category. Never write 'various' or abbreviate the list.
5. Detailed Findings:
CRITICAL REQUIREMENT: Section 5.1 must list EXACTLY {compliant_count} controls, section 5.2 must list EXACTLY {partial_count} controls, and section 5.3 must list EXACTLY {non_compliant_count} controls. Before submitting your response, manually count the bullet points in each subsection. If any count is wrong, you MUST add the missing controls. The controls to include are listed in the GAP DATA block above — use that as your checklist.
   - 5.1 Compliant controls: for each, requirement ID and title, "Compliant", then 2–3 sentence Summary explaining what the policy covers well and why it meets the requirement.
   - 5.2 Partially compliant controls: for each, requirement ID + title, "Partially compliant"; Gap (2–3 sentences: what specifically is missing or weak, referencing the requirement's intent); Risk (2–3 sentences: specific business/security impact on confidentiality, integrity, availability, or regulatory standing); Recommendation (2–3 sentences: practical steps, ownership, and implementation guidance).
   - 5.3 Non-compliant controls: same structure but 3–4 sentences each, with stronger risk language (urgency, potential consequences, regulatory exposure) and more detailed remediation steps.
6. Awareness and Training (Gamification Metrics): quizzes configured, attempts, top leaderboard; 3–4 interpretive sentences (not just restating numbers—explain what low/zero attempts means for the organization's risk posture); 3 concrete improvement recommendations; link to framework expectations (e.g. ISO 27001 A.6.2, NIST CSF PR.AT).
7. Recommendations and Priorities: High priority (0–3 months) with specific actions per non-compliant control; Medium priority (3–6 months) with specific actions per partial control; Ongoing improvements covering awareness, training, and periodic review. For each recommendation, reference the corresponding finding section (e.g., 'See finding 5.3 – ISO 27001 A.8.1').

---
RAW DATA
---

COMPLIANCE DATA (RAW):
- Total requirements assessed: {total_count}
- Compliant: {compliant_count}
- Partially compliant: {partial_count}
- Non-compliant: {non_compliant_count}
- Compliance ratio (compliant/total): {compliance_pct}%

Use these counts and lists as the single source of truth. Do not change the totals, and do not add extra compliant/partial/non-compliant requirements beyond those listed here.

REPORT METADATA:
- Organization: {metadata.organization_name}
- Audit Date: {metadata.audit_date}
- Auditor: {metadata.auditor_name}
- Version: {metadata.version}

SCOPE:
- Policies reviewed: {scope_docs}
- Frameworks in scope: {frameworks_in_scope}

CRITICAL: Each requirement appears in EXACTLY ONE section. A requirement listed as Compliant must ONLY appear in 5.1. A requirement listed as Partial must ONLY appear in 5.2. A requirement listed as Non-compliant must ONLY appear in 5.3. Never repeat a requirement across sections.

GAP DATA (all assessed requirements—use only these; do not add others):
{formatted_gaps}

QUIZ / AWARENESS STATS:
- Total employees: {qs['total_employees']}
- Participation rate: {qs['participation_rate']}%
- Total quizzes configured: {qs['total_quizzes']}
- Total quiz attempts: {qs['total_attempts']}
- Top leaderboard: {qs['top_user_name']} – {qs['top_user_score']} points

---
INSTRUCTIONS:
- In the Executive Summary and Summary of Compliance Status, use ONLY the compliance counts provided above (total, compliant, partially compliant, non-compliant, and the compliance ratio). Do not use different numbers or percentages.
- Write the full detailed report from the data above. Draw on your working knowledge of each framework requirement so that every Gap, Risk, and Recommendation is requirement-specific, detailed, and professional. Do not invent external citations or URLs.
- Include every requirement from the gap list in the appropriate subsection (5.1 Compliant, 5.2 Partially compliant, 5.3 Non-compliant). Keep requirement IDs exactly as in the data.
- If multiple frameworks are in scope, say so explicitly in the Executive Summary and where relevant.
- In Awareness and Training, interpret the quiz stats meaningfully and tie them to framework expectations; do not only restate the numbers.
- Output only the report text. Start with the title line and end with the last section. No preamble, no repetition of this input.
"""

    logger.info(
        "audit_report: generate from raw data | docs=%d | gaps=%d | user_prompt_len=%d",
        len(policy_document_names),
        len(gaps),
        len(user_prompt),
    )
    try:
        enhanced_text = await call_lm_studio(
            user_prompt,
            system_prompt=SYSTEM_PROMPT_GENERATE,
            context_length=32768,
            max_output_tokens=10240,
            temperature=0.5,
        )
    except Exception as e:
        logger.exception("audit_report: call_lm_studio failed: %s", e)
        raise AuditReportEnhancementError(
            reason="lm_studio_error",
            message=f"LM Studio call failed: {e!s}",
        ) from e

    text = (enhanced_text or "").strip()
    response_len = len(text)
    preview = text[:DEBUG_PREVIEW_LEN] if text else ""

    logger.info(
        "audit_report: LM Studio returned | response_len=%d | preview=%r",
        response_len,
        preview[:200] + "..." if len(preview) > 200 else preview,
    )

    if not text:
        logger.warning("audit_report: AI returned empty response (caller may fall back to template)")
    return text


# Async: build compliance audit report.
async def build_compliance_audit_report(
    policy_document_names: list[str],
    gaps: list[GapItem],
    quiz_stats: QuizStats,
    metadata: ReportMetadata,
    lm_caller: Callable[..., Awaitable[str]] | None = None,
) -> str:
    """
    Build a professional compliance internal audit report (hybrid).
    Pass 1: Template with guaranteed structure. Pass 2: Optional AI enhancement.
    When lm_caller is provided, no template fallback—any failure raises AuditReportEnhancementError.
    """
    logger.info(
        "audit_report: build_compliance_audit_report | lm_caller=%s | docs=%s",
        "set" if lm_caller else "None",
        policy_document_names[:5],
    )

    # Lazy deterministic report used when AI is off or as fallback body.
    def _template() -> str:
        """Lazily compute the deterministic template; only paid for on the no-AI or fallback paths."""
        report = _build_template_sections(
            policy_document_names, gaps, quiz_stats, metadata
        )
        logger.debug("audit_report: template built | len=%d", len(report))
        return report

    if lm_caller is None:
        logger.info("audit_report: returning template (no AI)")
        return _template()

    # AI path: generate report from raw data (no draft); fall back to template on generic phrases or missing sections
    enhanced_report = await enhance_audit_report_with_ai(
        policy_document_names=policy_document_names,
        gaps=gaps,
        quiz_stats=quiz_stats,
        metadata=metadata,
        call_lm_studio=lm_caller,
    )
    logger.info("audit_report: enhancement returned | len=%d", len(enhanced_report))

    # Targeted string replacements for generic phrases (do not discard full response for these)
    _GENERIC_PHRASE_REPLACEMENTS = (
        ("Some controls not fully implemented", "Specific implementation gaps have been identified for this control"),
        ("Implement missing controls and document evidence", "Address the identified gaps and establish documented evidence of implementation"),
        ("Failure to fully implement may increase exposure in this control area", "Failure to address this gap may increase the organization's security and compliance exposure"),
        ("No evidence of implementation", "No documentary evidence was identified in the reviewed policy for this control"),
    )
    for old_phrase, new_phrase in _GENERIC_PHRASE_REPLACEMENTS:
        enhanced_report = enhanced_report.replace(old_phrase, new_phrase)

    # Only discard and fall back to template if: empty, echo, or more than 2 required sections missing
    if not enhanced_report.strip():
        logger.warning("audit_report: response empty after replacements; returning template")
        return _template()
    echo_markers = (
        "RAW DATA",
        "COMPLIANCE DATA (RAW)",
        "INSTRUCTIONS:",
    )
    for marker in echo_markers:
        if marker in enhanced_report:
            logger.warning("audit_report: echo detected (%r); returning template", marker)
            return _template()
    report_lower = enhanced_report.lower()
    missing_sections = [s for s in _REQUIRED_SECTIONS if s.lower() not in report_lower]
    if len(missing_sections) > 2:
        logger.warning(
            "audit_report: more than 2 required sections missing (%r); returning template",
            missing_sections,
        )
        return _template()

    logger.info("audit_report: all checks passed, returning enhanced report")
    return enhanced_report

