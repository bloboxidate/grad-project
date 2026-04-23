"""Repair quiz JSON where options array is missing ] before correct_index."""

from __future__ import annotations

import json

from main import _extract_quiz_json, _repair_missing_options_array_close_before_correct_index


# Test repair inserts bracket before correct index.
def test_repair_inserts_bracket_before_correct_index():
    broken = (
        '{"questions":[{"question":"Q","options":["a","b","c","d","correct_index":2}]}'
    )
    fixed = _repair_missing_options_array_close_before_correct_index(broken)
    data = json.loads(fixed)
    assert data["questions"][0]["correct_index"] == 2
    assert len(data["questions"][0]["options"]) == 4


# Test extract accepts lm malformed options.
def test_extract_accepts_lm_malformed_options():
    broken = (
        '{"questions":[{"question":"A","options":["a","b","c","d"],"correct_index":3},'
        '{"question":"B","options":["a","b","c","d","correct_index":4}]}'
    )
    out = _extract_quiz_json(broken)
    assert out
    data = json.loads(out)
    assert len(data["questions"]) == 2
    assert len(data["questions"][1]["options"]) == 4

