"""Tests for parse_gaps_from_response (model output shape variations)."""

from __future__ import annotations

import json

from policy_gap import parse_gaps_from_response


# Test parse requirements wrapper array.
def test_parse_requirements_wrapper_array():
    payload = {
        "requirements": [
            {
                "policy": "Doc.txt",
                "framework": "FW-A",
                "requirement": "REQ-1",
                "status": "Partial",
                "severity": "Medium",
                "missingControls": ["gap one"],
                "recommendations": "fix one",
            },
            {
                "policy": "Doc.txt",
                "framework": "FW-B",
                "requirement": "REQ-2",
                "status": "Gap",
                "severity": "High",
                "missingControls": ["gap two"],
                "recommendations": "fix two",
            },
        ]
    }
    text = json.dumps(payload)
    out = parse_gaps_from_response(text, response_prefix=None)
    assert len(out) == 2
    assert "REQ-1" in (out[0].get("requirement") or "")
    assert "REQ-2" in (out[1].get("requirement") or "")


# Test parse hoist nested gap rows inside missing controls.
def test_parse_hoist_nested_gap_rows_inside_missing_controls():
    """Local models sometimes splice the next requirement object into missingControls."""
    inner = {
        "policy": "P.txt",
        "framework": "CBE Cybersecurity Framework",
        "requirement": "CBE CSF GOV-1 Board-approved cybersecurity strategy & policy",
        "status": "Partial",
        "severity": "Medium",
        "missingControls": [
            "First gap text.",
            {
                "policy": "P.txt",
                "framework": "EG-CERT Guidelines",
                "requirement": "EG-CERT IR-1 Documented incident response procedure",
                "status": "Partial",
                "severity": "Medium",
                "missingControls": ["IR gap"],
                "recommendations": "Document IRP",
            },
        ],
        "recommendations": "",
    }
    payload = {"requirements": [inner]}
    text = json.dumps(payload)
    out = parse_gaps_from_response(text, response_prefix=None)
    assert len(out) == 2
    reqs = [g.get("requirement") or "" for g in out]
    assert any("CBE CSF GOV-1 Board-approved cybersecurity strategy & policy" in r for r in reqs)
    assert any("EG-CERT IR-1 Documented incident response procedure" in r for r in reqs)
    mc0 = out[0].get("missingControls") or []
    assert len(mc0) == 1
    assert mc0[0] == "First gap text."


# Test parse loose object with preamble.
def test_parse_loose_object_with_preamble():
    payload = {
        "requirements": [
            {
                "policy": "D",
                "framework": "F",
                "requirement": "R-1",
                "status": "Compliant",
                "severity": "Low",
                "missingControls": [],
                "recommendations": "",
            }
        ]
    }
    text = 'Here you go: ' + json.dumps(payload) + ' thanks'
    out = parse_gaps_from_response(text, response_prefix=None)
    assert len(out) == 1
    assert out[0].get("status") == "Compliant"

