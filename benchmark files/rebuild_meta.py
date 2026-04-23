"""
Rebuild grc_test_set_meta.jsonl from grc_test_set.jsonl by classifying each
sample from its own content. This is the authoritative fix because it is
derived directly from the test file, so alignment is guaranteed.

Top-level category is inferred from the gold answer's first-line header and,
when ambiguous, from whether the user prompt contains a company/governorate.

Fine-grained category field is kept compatible with the original schema
(e.g. "factual/ISO 27001:2022", "scenario/PCI DSS v4.0",
"crosswalk/SOC 2", "pairwise-compare", "policy-drafting/ISO 27001:2022",
"kpis/SOC 2", "interview-audit/NIST CSF 2.0", "egypt/<regulator-or-law>").
"""
import json
import re
from collections import Counter
from pathlib import Path

TEST = Path("grc_test_set.jsonl")
META = Path("grc_test_set_meta.jsonl")

FRAMEWORKS = ["ISO 27001:2022", "PCI DSS v4.0", "NIST CSF 2.0", "SOC 2"]

GOVERNORATES = [
    "Cairo", "Giza", "Alexandria", "Port Said", "Suez", "Ismailia",
    "Damietta", "Dakahlia", "Sharqia", "Qalyubia", "Kafr El Sheikh",
    "Gharbia", "Monufia", "Beheira", "Fayoum", "Beni Suef", "Minya",
    "Asyut", "Sohag", "Qena", "Luxor", "Aswan", "Red Sea", "New Valley",
    "Matrouh", "North Sinai", "South Sinai", "Mansoura", "Tanta",
    "Hurghada", "Sharm El Sheikh",
]

COMPANY_DESCRIPTORS_RE = re.compile(
    r"\b("
    r"Cyber Insurance|Marine Insurance|Health Cloud|Cloud Services|"
    r"Manufacturing|Media Group|Furniture Export|Smart City Operator|"
    r"Airport Ground Services|Free Zone|Power|Energy|Logistics|"
    r"Telecom(?:munications)?|Bank|Holdings|Financial Services|"
    r"Payment Services|Hospitality|Tourism|FinTech|Data Center|"
    r"Retail Group|E-?Commerce|Pharmaceuticals|Agro|Shipping|"
    r"Construction|Cement|Textiles|Petroleum|Oil & Gas|"
    r"Broadcasting|Insurance|Trading|Export|Industries"
    r")\b"
)
GOV_RE = re.compile(
    r"\b(" + "|".join(re.escape(g) for g in GOVERNORATES) + r")\b"
)
APPLIED_TO_RE = re.compile(r"\*?Applied to ", re.IGNORECASE)


def detect_framework(text: str) -> str | None:
    # longest first to avoid "SOC 2" catching inside "ISO ..."
    for fw in FRAMEWORKS:
        if fw in text:
            return fw
    return None


def detect_egypt_instrument(gold_first_line: str) -> str | None:
    """Map an Egyptian regulatory header to a compact regulator/law label."""
    s = gold_first_line
    patterns = [
        (r"Egyptian Personal Data Protection Law", "Personal Data Protection Law (Law 151/2020)"),
        (r"Egyptian Central Bank and Banking Sector Law", "Banking Sector Law (Law 194/2020)"),
        (r"CBE Cybersecurity Framework",               "CBE Cybersecurity Framework"),
        (r"FRA cybersecurity regulations",             "FRA cybersecurity regulations"),
        (r"NTRA security standards",                   "NTRA security standards"),
        (r"EG-CERT guidelines",                        "EG-CERT guidelines"),
        (r"Anti-?Cybercrime Law",                      "Anti-Cybercrime Law (Law 175/2018)"),
        (r"E-?Signature Law",                          "E-Signature Law"),
        (r"Telecommunications? Regulation Law",        "Telecommunications Regulation Law"),
        (r"ITIDA",                                     "ITIDA"),
        (r"MCIT",                                      "MCIT"),
        (r"Egyptian Consumer Protection",              "Consumer Protection Law"),
        (r"Egyptian Labour Law",                       "Labour Law"),
    ]
    for pat, label in patterns:
        if re.search(pat, s):
            return label
    # Generic fallbacks
    if "Egypt" in s or "Egyptian" in s:
        return "Egyptian regulation (other)"
    return None


def is_scenario(user: str, gold: str) -> bool:
    """Scenario questions apply a control to a specific fictional company.

    The cleanest signal is in the gold answer itself, which follows one of
    two stable templates produced by the original generator:

      factual  →  gold begins with `**<ID> — <name> (<framework>)**`
      scenario →  gold begins with `This answer concerns **<ID> — <name>**
                  under **<framework>** for **<company>** (<desc>)...`

    We also catch a handful of user-prompt lead-ins for robustness.
    """
    if gold.lstrip().startswith("This answer concerns"):
        return True
    if APPLIED_TO_RE.search(gold):
        return True
    if "operates in" in user and "governorate" in user.lower():
        return True
    scenario_leadins = (
        "An incident at ",
        "A customer of ",
        "Our CISO at ",
        "Our auditor at ",
        "Our internal auditor at ",
        "A due-diligence review at ",
        "During an audit at ",
    )
    if any(p in user for p in scenario_leadins):
        return True
    if GOV_RE.search(user) and COMPANY_DESCRIPTORS_RE.search(user):
        return True
    if re.search(r" at [A-Z][A-Za-z0-9&\-\. ]+(?:Insurance|Cloud|Manufacturing|Group|Services|Bank|Industries|Operator|Holdings|Export|Zone|Power|Telecom|FinTech|Logistics|Center|Tourism|Retail|Airport|Broadcasting|Shipping|Textiles|Pharmaceuticals|Agro|Construction|Cement|Petroleum)\b", user):
        return True
    return False


def classify(user: str, gold: str) -> str:
    first_line = gold.split("\n", 1)[0].strip()

    # 1) Pairwise comparison
    if first_line.startswith("**Comparison:") and " vs " in first_line:
        return "pairwise-compare"

    # 2) Crosswalk  -> extract the explicit source framework
    if first_line.startswith("**Crosswalk for"):
        m = re.search(r"source framework:\s*([^)]+)\)", first_line)
        fw = m.group(1).strip() if m else (detect_framework(first_line) or "unknown")
        return f"crosswalk/{fw}"

    # 3) Policy drafting
    if first_line.startswith("**Policy statement to satisfy"):
        return f"policy-drafting/{detect_framework(first_line) or 'unknown'}"

    # 4) KPIs
    if first_line.startswith("**KPIs for"):
        return f"kpis/{detect_framework(first_line) or 'unknown'}"

    # 5) Interview / audit-prep guide
    if first_line.startswith("**Interview and audit-prep guide for"):
        return f"interview-audit/{detect_framework(first_line) or 'unknown'}"

    # 6) Egyptian regulatory  (no international framework in the header)
    egypt_label = detect_egypt_instrument(first_line)
    if egypt_label and detect_framework(first_line) is None:
        return f"egypt/{egypt_label}"

    # 7) Factual vs scenario  (plain control description headers)
    fw = detect_framework(first_line) or detect_framework(gold) or "unknown"
    if is_scenario(user, gold):
        return f"scenario/{fw}"
    return f"factual/{fw}"


TOP_MAP = {
    "factual":          "factual",
    "scenario":         "scenario",
    "crosswalk":        "crosswalk",
    "pairwise-compare": "pairwise-compare",
    "policy-drafting":  "policy-drafting",
    "kpis":             "kpi-metrics",
    "interview-audit":  "interview-audit",
    "egypt":            "egypt-regulatory",
}


def top_cat(fine: str) -> str:
    head = fine.split("/", 1)[0]
    return TOP_MAP.get(head, "other")


def main() -> None:
    test = [json.loads(l) for l in TEST.open("r", encoding="utf-8") if l.strip()]
    print(f"Test samples: {len(test)}")

    classified = []
    for i, rec in enumerate(test):
        conv = rec["conversations"]
        user = next(c["content"] for c in conv if c["role"] == "user")
        gold = next(c["content"] for c in conv if c["role"] == "assistant")
        classified.append(classify(user, gold))

    fine_counts = Counter(classified)
    top_counts = Counter(top_cat(c) for c in classified)

    print("\nTop-level category distribution:")
    for cat, n in sorted(top_counts.items(), key=lambda x: -x[1]):
        print(f"  {cat:20s} {n:>5}")

    print(f"\nUnique fine-grained categories: {len(fine_counts)}")
    print("Top 20 fine-grained categories:")
    for c, n in fine_counts.most_common(20):
        print(f"  {n:>5}  {c}")

    unknown = [i for i, c in enumerate(classified) if top_cat(c) == "other" or "unknown" in c]
    if unknown:
        print(f"\n[WARN] {len(unknown)} records had fallback/unknown classification.")
        for i in unknown[:5]:
            print(f"  idx={i}  fine='{classified[i]}'")
            print(f"    user: {test[i]['conversations'][1]['content'][:120]!r}")
            print(f"    gold: {test[i]['conversations'][2]['content'][:120]!r}")
    else:
        print("\n[OK] Every record classified confidently.")

    with META.open("w", encoding="utf-8") as f:
        for i, cat in enumerate(classified):
            f.write(json.dumps({"index": i, "category": cat}, ensure_ascii=False) + "\n")
    print(f"\nWrote {len(classified)} lines to {META}")


if __name__ == "__main__":
    main()
