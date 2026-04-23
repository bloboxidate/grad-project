import json, random

path = r"c:\Users\Hosam\Desktop\Cyber Security\year 3\grad_project\datasets\dataset v3\grc_dataset_v4.jsonl"

gap_examples = []
with open(path, encoding="utf-8") as f:
    for line in f:
        try:
            record = json.loads(line)
            if record.get("task") == "gap_analysis":
                gap_examples.append(record)
        except:
            pass

for ex in random.sample(gap_examples, 3):
    assistant_msg = next(
        (m["content"] for m in ex["messages"] if m["role"] == "assistant"), ""
    )
    parsed = json.loads(assistant_msg)
    for req in parsed.get("requirements", [])[:2]:
        print(f"ID:          {req.get('id')}")
        print(f"description: {req.get('description')}")
        print(f"status:      {req.get('status')}")
        print(f"evidence:    {req.get('evidence', '')[:100]}")
        print(f"gap:         {req.get('gap', '')[:120]}")
        print(f"remediation: {req.get('remediation', '')[:120]}")
        print()
    print("=" * 60)