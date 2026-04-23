import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from policy_gap import _balance_brackets, _repair_unclosed_string_arrays


# Test repair unclosed missing controls.
def test_repair_unclosed_missing_controls():
    broken = '{"missingControls": ["No reference found."}'
    fixed = _repair_unclosed_string_arrays(broken)
    parsed = json.loads(fixed)
    assert isinstance(parsed["missingControls"], list)
    assert len(parsed["missingControls"]) == 1


# Test balance brackets multiple objects.
def test_balance_brackets_multiple_objects():
    broken = '[{"status": "Gap", "missingControls": ["Missing item 1."}, {"status": "Partial", "missingControls": ["Missing item 2."}'
    fixed = _repair_unclosed_string_arrays(broken)
    fixed = _balance_brackets(fixed)
    parsed = json.loads(fixed)
    assert len(parsed) == 2

