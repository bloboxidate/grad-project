"""Step 1 diagnostics — run before any fixes."""
import json
from collections import Counter

PATH = "C:/Users/Hosam/Desktop/Cyber Security/year 3/grad_project/datasets/dataset v3/polisync_sft.jsonl"

BOILERPLATE_GAP = "does not specify frequency, owner, or evidence retention"
BOILERPLATE_REM = "define owner, cadence, and required evidence artefacts"

total = 0
ga_records = 0
ga_boilerplate_gap_records = 0
ga_boilerplate_rem_records = 0
ga_with_description = 0
ga_dup_evidence_records = 0
total_requirements = 0
gap_counter = Counter()
rem_counter = Counter()

with open(PATH, encoding="utf-8") as f:
    for line in f:
        total += 1
        rec = json.loads(line)
        if rec.get("task") != "gap_analysis":
            continue
        ga_records += 1

        assistant_content = None
        for msg in rec["messages"]:
            if msg["role"] == "assistant":
                assistant_content = msg["content"]
                break
        if not assistant_content:
            continue

        try:
            data = json.loads(assistant_content)
        except Exception:
            continue

        reqs = data.get("requirements", [])
        has_boilerplate_gap = False
        has_boilerplate_rem = False
        has_desc = False
        evidence_list = []

        for r in reqs:
            total_requirements += 1
            gap = r.get("gap", "") or ""
            rem = r.get("remediation", "") or ""
            desc = r.get("description", "") or ""
            ev = r.get("evidence", "") or ""

            if BOILERPLATE_GAP in gap:
                has_boilerplate_gap = True
            if BOILERPLATE_REM in rem:
                has_boilerplate_rem = True
            if desc.strip():
                has_desc = True

            if gap.strip():
                gap_counter[gap.strip()] += 1
            if rem.strip():
                rem_counter[rem.strip()] += 1
            if ev.strip():
                evidence_list.append(ev.strip())

        if has_boilerplate_gap:
            ga_boilerplate_gap_records += 1
        if has_boilerplate_rem:
            ga_boilerplate_rem_records += 1
        if has_desc:
            ga_with_description += 1

        if len(evidence_list) != len(set(evidence_list)):
            ga_dup_evidence_records += 1

print("=" * 60)
print("STEP 1 DIAGNOSTICS")
print("=" * 60)
print(f"Total records:                       {total:,}")
print(f"gap_analysis records:                {ga_records:,}")
print(f"Other task records:                  {total - ga_records:,}")
print()
print(f"Total requirements (across all GA):  {total_requirements:,}")
print()
print(f"GA records with boilerplate gap:     {ga_boilerplate_gap_records:,}")
print(f"GA records with boilerplate rem:     {ga_boilerplate_rem_records:,}")
print(f"GA records with ANY description:     {ga_with_description:,}")
print(f"GA records with duplicate evidence:  {ga_dup_evidence_records:,}")
print()
print("Top 10 most common GAP phrases:")
for phrase, count in gap_counter.most_common(10):
    print(f"  [{count:6,}] {phrase[:100]}")
print()
print("Top 10 most common REMEDIATION phrases:")
for phrase, count in rem_counter.most_common(10):
    print(f"  [{count:6,}] {phrase[:100]}")
