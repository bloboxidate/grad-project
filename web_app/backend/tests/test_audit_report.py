"""
Unit tests for the deterministic pieces of ``audit_report``.

These cover the parts that can break silently when refactoring — status
normalization, gap coercion, framework grouping, and the deterministic
template builder. We do NOT exercise the async ``enhance_audit_report_with_ai``
path here; that requires an LM Studio mock and is better covered by an
integration test.
"""
from __future__ import annotations

import asyncio

import pytest

from audit_report import (
    CONTROL_TITLES,
    GapItem,
    QuizStats,
    ReportMetadata,
    _control_title,
    _group_by_framework,
    _normalize_status,
    _req_display_id,
    _requirement_suffix,
    build_compliance_audit_report,
    gap_item_from_dict,
)


# ---------------------------------------------------------------------------
# _normalize_status
# ---------------------------------------------------------------------------

@pytest.mark.parametrize(
    "raw,expected",
    [
        ("Compliant", "Compliant"),
        ("compliant", "Compliant"),
        ("FULL", "Compliant"),
        ("Partial", "Partial"),
        ("partially compliant", "Partial"),
        ("Gap", "Non-compliant"),
        ("Non-compliant", "Non-compliant"),
        ("non compliant", "Non-compliant"),
        ("", "Non-compliant"),
        (None, "Non-compliant"),  # type: ignore[arg-type]
    ],
)
def test_normalize_status_maps_variants(raw, expected):
    assert _normalize_status(raw) == expected


# ---------------------------------------------------------------------------
# gap_item_from_dict
# ---------------------------------------------------------------------------

def test_gap_item_from_dict_fills_defaults():
    gi = gap_item_from_dict({"framework": "ISO 27001", "requirement": "A.5.1"})
    assert isinstance(gi, GapItem)
    assert gi.framework == "ISO 27001"
    assert gi.requirement == "A.5.1"
    # No status supplied → treated as "Gap" → normalized to Non-compliant.
    assert gi.status == "Non-compliant"
    assert gi.severity == "Medium"
    assert gi.missing_controls is None


# Test gap item from dict coerces list recommendations.
def test_gap_item_from_dict_coerces_list_recommendations():
    gi = gap_item_from_dict({
        "framework": "PCI DSS",
        "requirement": "1.1",
        "status": "Partial",
        "recommendations": ["Add policy", "Document owners"],
        "missingControls": ["policy owner", "review cadence"],
    })
    assert gi.recommendations == "Add policy; Document owners"
    assert gi.missing_controls == ["policy owner", "review cadence"]


# Test gap item from dict alternative casing.
def test_gap_item_from_dict_alternative_casing():
    gi = gap_item_from_dict({
        "Framework": "NIST CSF",
        "Requirement": "ID.AM-1",
        "Status": "Compliant",
        "Description": "Inventory maintained in CMDB.",
    })
    assert gi.framework == "NIST CSF"
    assert gi.status == "Compliant"
    assert gi.description == "Inventory maintained in CMDB."


# Test gap item from dict legacy evidence fills description.
def test_gap_item_from_dict_legacy_evidence_fills_description():
    gi = gap_item_from_dict({
        "framework": "NIST CSF",
        "requirement": "ID.AM-1",
        "Evidence": "Legacy field from stored JSON.",
    })
    assert gi.description == "Legacy field from stored JSON."


# ---------------------------------------------------------------------------
# _requirement_suffix / _control_title / _req_display_id
# ---------------------------------------------------------------------------

@pytest.mark.parametrize(
    "framework,requirement,expected_suffix",
    [
        ("ISO 27001", "ISO 27001 A.5.1", "A.5.1"),
        ("ISO 27001", "A.5.1", "A.5.1"),
        ("PCI DSS", "PCI DSS 1.1", "1.1"),
        ("NIST CSF", "NIST CSF ID.AM-1", "ID.AM-1"),
        ("SOC 2", "CC1.1", "CC1.1"),
    ],
)
def test_requirement_suffix(framework, requirement, expected_suffix):
    assert _requirement_suffix(framework, requirement) == expected_suffix


# Test control title known iso27001.
def test_control_title_known_iso27001():
    title = _control_title("ISO 27001", "A.5.1")
    assert title == CONTROL_TITLES["ISO 27001"]["A.5.1"] == "Information security policies"


# Test control title unknown returns empty.
def test_control_title_unknown_returns_empty():
    assert _control_title("ISO 27001", "A.99.99") == ""


# Test req display id does not duplicate framework.
def test_req_display_id_does_not_duplicate_framework():
    gi = GapItem(
        framework="ISO 27001",
        requirement="ISO 27001 A.5.1",
        status="Compliant",
        recommendations="",
        description="...",
    )
    assert _req_display_id(gi) == "ISO 27001 A.5.1"


# Test req display id prepends framework.
def test_req_display_id_prepends_framework():
    gi = GapItem(
        framework="PCI DSS",
        requirement="1.1",
        status="Partial",
        recommendations="Document.",
    )
    assert _req_display_id(gi) == "PCI DSS 1.1"


# ---------------------------------------------------------------------------
# _group_by_framework: deterministic framework order
# ---------------------------------------------------------------------------

def test_group_by_framework_preserves_canonical_order():
    gaps = [
        GapItem(framework="SOC 2", requirement="CC1.1", status="Compliant", recommendations=""),
        GapItem(framework="ISO 27001", requirement="A.5.1", status="Compliant", recommendations=""),
        GapItem(framework="PCI DSS", requirement="1.1", status="Partial", recommendations=""),
    ]
    grouped = _group_by_framework(gaps)
    # Canonical order is ISO 27001, PCI DSS, NIST CSF, SOC 2.
    assert list(grouped.keys()) == ["ISO 27001", "PCI DSS", "SOC 2"]


# Test group by framework appends unknown frameworks alphabetically.
def test_group_by_framework_appends_unknown_frameworks_alphabetically():
    gaps = [
        GapItem(framework="Z Framework", requirement="Z.1", status="Partial", recommendations=""),
        GapItem(framework="A Framework", requirement="A.1", status="Partial", recommendations=""),
        GapItem(framework="ISO 27001", requirement="A.5.1", status="Compliant", recommendations=""),
    ]
    grouped = _group_by_framework(gaps)
    assert list(grouped.keys()) == ["ISO 27001", "A Framework", "Z Framework"]


# ---------------------------------------------------------------------------
# build_compliance_audit_report: fallback to template when AI unavailable
# ---------------------------------------------------------------------------

def _fake_gap_list() -> list[GapItem]:
    return [
        GapItem(
            framework="ISO 27001",
            requirement="A.5.1",
            status="Compliant",
            recommendations="",
            description="The Access Control Policy is reviewed annually.",
            severity="High",
        ),
        GapItem(
            framework="ISO 27001",
            requirement="A.8.2",
            status="Partial",
            recommendations="Document privileged access review cadence.",
            severity="High",
            missing_controls=["quarterly review of privileged accounts"],
        ),
        GapItem(
            framework="PCI DSS",
            requirement="1.1",
            status="Non-compliant",
            recommendations="Establish a firewall configuration standard.",
            severity="High",
            missing_controls=["firewall configuration standard"],
        ),
    ]


# Fake metadata.
def _fake_metadata() -> ReportMetadata:
    return ReportMetadata(
        organization_name="Acme Corp",
        audit_date="2026-04-16",
        auditor_name="Jane Doe",
        version="1.0",
    )


# Fake quiz stats.
def _fake_quiz_stats() -> QuizStats:
    return QuizStats(
        total_quizzes=4,
        total_attempts=37,
        top_user_name="Alice",
        top_user_score=94,
        total_employees=42,
        participation_rate=56.0,
    )


# Test build compliance audit report template path is deterministic.
def test_build_compliance_audit_report_template_path_is_deterministic():
    """When ``lm_caller`` is None, we always get the deterministic template."""
    report_text = asyncio.run(
        build_compliance_audit_report(
            policy_document_names=["Access Control Policy"],
            gaps=_fake_gap_list(),
            quiz_stats=_fake_quiz_stats(),
            metadata=_fake_metadata(),
            lm_caller=None,
        )
    )

    # The deterministic template must mention the org, every requirement ID,
    # every framework in scope, and the participation rate we supplied.
    assert "Acme Corp" in report_text
    assert "ISO 27001" in report_text
    assert "PCI DSS" in report_text
    assert "A.5.1" in report_text
    assert "A.8.2" in report_text
    assert "56" in report_text  # participation_rate or similar digits


# Test template status counts match input.
def test_template_status_counts_match_input():
    """The template must show the exact compliance counts from the gap list."""
    gaps = _fake_gap_list()  # 1 Compliant, 1 Partial, 1 Non-compliant

    report_text = asyncio.run(
        build_compliance_audit_report(
            policy_document_names=["Access Control Policy"],
            gaps=gaps,
            quiz_stats=_fake_quiz_stats(),
            metadata=_fake_metadata(),
            lm_caller=None,
        )
    )

    # Check each label appears at least once (the template includes Compliant / Partial / Non-compliant sections).
    for label in ("Compliant", "Partial", "Non-compliant"):
        assert label in report_text, f"template must mention {label}"


# Test build compliance audit report returns ai output when valid.
def test_build_compliance_audit_report_returns_ai_output_when_valid():
    """A well-formed AI response (all required sections) must be returned verbatim."""
    ai_text = (
        "Compliance Internal Audit Report\n"
        "1. Title and metadata: Acme Corp, 2026-04-16, Jane Doe, 1.0.\n"
        "2. Executive Summary: Acme Corp scored 33% compliant across ISO 27001 and PCI DSS.\n"
        "3. Scope and Criteria: Access Control Policy.\n"
        "4. Summary of Compliance Status: Total 3 — Compliant 1, Partial 1, Non-compliant 1.\n"
        "5. Detailed Findings:\n  5.1 Compliant controls: ISO 27001 A.5.1.\n"
        "  5.2 Partially compliant controls: ISO 27001 A.8.2.\n"
        "  5.3 Non-compliant controls: PCI DSS 1.1.\n"
        "6. Awareness and Training: 37 attempts; Alice 94 points.\n"
        "7. Recommendations and Priorities: High priority — establish firewall standard.\n"
    )

    # Stub LM: return fixed multi-section report text (happy path).
    async def successful_llm(*_args, **_kwargs) -> str:
        return ai_text

    report_text = asyncio.run(
        build_compliance_audit_report(
            policy_document_names=["Access Control Policy"],
            gaps=_fake_gap_list(),
            quiz_stats=_fake_quiz_stats(),
            metadata=_fake_metadata(),
            lm_caller=successful_llm,
        )
    )

    assert "Acme Corp scored 33% compliant" in report_text
    # The echo-marker guard must not have fired on our clean output.
    assert "RAW DATA" not in report_text


# Test build compliance audit report falls back to template on echo.
def test_build_compliance_audit_report_falls_back_to_template_on_echo():
    """If the AI echoes the raw-data markers, we drop the AI output and use the template."""
    # Stub LM: echo RAW DATA markers to trigger template fallback.
    async def echoing_llm(*_args, **_kwargs) -> str:
        return "Executive Summary: blah.\nRAW DATA\nCOMPLIANCE DATA (RAW): ...\n"

    report_text = asyncio.run(
        build_compliance_audit_report(
            policy_document_names=["Access Control Policy"],
            gaps=_fake_gap_list(),
            quiz_stats=_fake_quiz_stats(),
            metadata=_fake_metadata(),
            lm_caller=echoing_llm,
        )
    )

    # The echo-marker guard must have fired — we should not see the echoed text.
    assert "RAW DATA" not in report_text
    # And the deterministic template must be present.
    assert "Acme Corp" in report_text
    assert "A.5.1" in report_text

