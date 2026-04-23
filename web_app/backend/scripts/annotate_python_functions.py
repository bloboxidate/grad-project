"""
Insert a one-line # comment above each function/async function (above decorators if any)
when the line above the decorator block is not already a comment.

Run from repo root: python backend/scripts/annotate_python_functions.py
"""
from __future__ import annotations

import ast
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BACKEND = ROOT / "backend"


def _human_purpose(name: str) -> str:
    if name in ("upgrade", "downgrade"):
        return f"Alembic {name} for this revision."
    s = re.sub(r"_+", " ", name).strip()
    if not s:
        return "Function."
    s = s[0].upper() + s[1:]
    if not s.endswith("."):
        s += "."
    return s


def _function_start_lineno(node: ast.FunctionDef | ast.AsyncFunctionDef) -> int:
    lines = [node.lineno]
    for d in node.decorator_list:
        ln = getattr(d, "lineno", None)
        if ln is not None:
            lines.append(ln)
    return min(lines)


def annotate_file(path: Path) -> bool:
    text = path.read_text(encoding="utf-8")
    try:
        tree = ast.parse(text)
    except SyntaxError:
        return False
    lines = text.split("\n")
    funcs: list[tuple[int, str, bool]] = []
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            funcs.append((_function_start_lineno(node), node.name, isinstance(node, ast.AsyncFunctionDef)))
    funcs.sort(key=lambda t: -t[0])
    changed = False
    for start_lineno, name, is_async in funcs:
        insert_at = start_lineno - 1  # 0-based index where comment line will be inserted
        if insert_at < 0 or insert_at > len(lines):
            continue
        # Use `def` line for indent (decorators share same indent)
        def_idx = start_lineno - 1
        while def_idx < len(lines) and not lines[def_idx].lstrip().startswith(("def ", "async def ")):
            def_idx += 1
        if def_idx >= len(lines):
            continue
        def_line = lines[def_idx]
        if not def_line.lstrip().startswith(("def ", "async def ")):
            continue
        indent = len(def_line) - len(def_line.lstrip())
        prefix = def_line[:indent]
        prev_idx = insert_at - 1
        while prev_idx >= 0 and not lines[prev_idx].strip():
            prev_idx -= 1
        if prev_idx >= 0 and lines[prev_idx].strip().startswith("#"):
            continue
        purpose = _human_purpose(name)
        if is_async:
            purpose = "Async: " + purpose[0].lower() + purpose[1:]
        comment = f"{prefix}# {purpose}"
        lines.insert(insert_at, comment)
        changed = True
    if changed:
        out = "\n".join(lines)
        if text.endswith("\n"):
            out += "\n"
        path.write_text(out, encoding="utf-8")
    return changed


def main() -> None:
    targets = sorted(BACKEND.rglob("*.py"))
    n = 0
    for p in targets:
        if "__pycache__" in p.parts:
            continue
        if p.name == "annotate_python_functions.py":
            continue
        if annotate_file(p):
            print("annotated", p.relative_to(ROOT))
            n += 1
    print(f"done; {n} files updated")


if __name__ == "__main__":
    main()
    sys.exit(0)
