"""Mutation testing (QR-5): measure whether the tests notice small, deliberate faults.

Usage: python tools/mutation.py [--module parser schedule ...] [--label L] [--suite SUITE]
Writes evidence/mutation/LABEL.json (summary + every surviving mutant).

Why a small custom tool: mutmut 3 needs fork() (not available on Windows) and mutmut 2 rewrote
files in a way that broke on this Windows/OneDrive setup (see docs/LO3-results.md). This tool
uses the same classic operators (AOR, ROR, LCR, UOI, constant replacement, return-value removal)
on the AST, writes each mutant to the real file, runs the module's mapped tests with -x and a
timeout, then restores the file. A mutant is *killed* if the tests fail or time out.

Equivalent mutants (changes that cannot alter behaviour) are listed by hand in
EQUIVALENT below with a reason, and excluded from the score.
"""

from __future__ import annotations

import argparse
import ast
import json
import subprocess
import sys
import time
from dataclasses import asdict, dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src" / "cronlens"

# Which tests to run for mutants of each module (fast, but covering every level that uses it).
SUITES = {
    "parser": [
        "tests/unit/test_parser.py",
        "tests/unit/test_schedule.py",
        "tests/property/test_engine_properties.py",
        "tests/fuzz/test_fuzz.py::test_rr1",
    ],
    "schedule": [
        "tests/unit/test_schedule.py",
        "tests/integration/test_timezones.py",
        "tests/property/test_engine_properties.py",
    ],
    "scheduler": ["tests/integration/test_scheduler.py", "tests/property/test_scheduler_model.py"],
    "store": ["tests/integration/test_store.py", "tests/integration/test_scheduler.py"],
}

# (module, line, operator, original -> mutated): reason it is equivalent.
EQUIVALENT: dict[tuple[str, int, str], str] = {}

COMPARE_SWAPS = {
    ast.Lt: ast.LtE,
    ast.LtE: ast.Lt,
    ast.Gt: ast.GtE,
    ast.GtE: ast.Gt,
    ast.Eq: ast.NotEq,
    ast.NotEq: ast.Eq,
    ast.In: ast.NotIn,
    ast.NotIn: ast.In,
    ast.Is: ast.IsNot,
    ast.IsNot: ast.Is,
}
BINOP_SWAPS = {
    ast.Add: ast.Sub,
    ast.Sub: ast.Add,
    ast.Mult: ast.FloorDiv,
    ast.FloorDiv: ast.Mult,
    ast.Mod: ast.Mult,
}


@dataclass
class Mutant:
    module: str
    line: int
    operator: str
    description: str
    status: str = "pending"  # killed | survived | timeout | equivalent


class _Collector(ast.NodeVisitor):
    """Find every mutation site; each site is identified by its visit index."""

    def __init__(self) -> None:
        self.sites: list[tuple[int, str, str]] = []  # (line, operator, description)
        self._docstrings: set[int] = set()

    def visit_Module(self, node: ast.Module) -> None:  # noqa: N802
        for n in ast.walk(node):
            if isinstance(n, ast.FunctionDef | ast.ClassDef | ast.Module) and n.body:
                first = n.body[0]
                if isinstance(first, ast.Expr) and isinstance(first.value, ast.Constant):
                    self._docstrings.add(id(first.value))
        self.generic_visit(node)

    def visit_Compare(self, node: ast.Compare) -> None:  # noqa: N802
        for op in node.ops:
            if type(op) in COMPARE_SWAPS:
                self.sites.append(
                    (
                        node.lineno,
                        "ROR",
                        f"{type(op).__name__} -> {COMPARE_SWAPS[type(op)].__name__}",
                    )
                )
        self.generic_visit(node)

    def visit_BinOp(self, node: ast.BinOp) -> None:  # noqa: N802
        if type(node.op) in BINOP_SWAPS:
            self.sites.append(
                (
                    node.lineno,
                    "AOR",
                    f"{type(node.op).__name__} -> {BINOP_SWAPS[type(node.op)].__name__}",
                )
            )
        self.generic_visit(node)

    def visit_BoolOp(self, node: ast.BoolOp) -> None:  # noqa: N802
        self.sites.append((node.lineno, "LCR", f"{type(node.op).__name__} -> swapped"))
        self.generic_visit(node)

    def visit_UnaryOp(self, node: ast.UnaryOp) -> None:  # noqa: N802
        if isinstance(node.op, ast.Not):
            self.sites.append((node.lineno, "UOD", "remove not"))
        self.generic_visit(node)

    def visit_Constant(self, node: ast.Constant) -> None:  # noqa: N802
        if id(node) in self._docstrings:
            return
        if isinstance(node.value, bool):
            self.sites.append((node.lineno, "CRP", f"{node.value} -> {not node.value}"))
        elif isinstance(node.value, int):
            self.sites.append((node.lineno, "CRP", f"{node.value} -> {node.value + 1}"))

    def visit_Return(self, node: ast.Return) -> None:  # noqa: N802
        if node.value is not None and not (
            isinstance(node.value, ast.Constant) and node.value.value is None
        ):
            self.sites.append((node.lineno, "RVR", "return value -> None"))
        self.generic_visit(node)

    def visit_JoinedStr(self, node: ast.JoinedStr) -> None:  # noqa: N802
        return  # do not mutate inside error-message f-strings (only text would change)


class _Mutator(ast.NodeTransformer):
    """Apply exactly the mutation at site number `target` (same visit order as _Collector)."""

    def __init__(self, target: int, docstrings: set[int]) -> None:
        self.target = target
        self.index = -1
        self.docstrings = docstrings

    def _hit(self) -> bool:
        self.index += 1
        return self.index == self.target

    def visit_Compare(self, node: ast.Compare) -> ast.AST:  # noqa: N802
        for i, op in enumerate(node.ops):
            if type(op) in COMPARE_SWAPS and self._hit():
                node.ops[i] = COMPARE_SWAPS[type(op)]()
        self.generic_visit(node)
        return node

    def visit_BinOp(self, node: ast.BinOp) -> ast.AST:  # noqa: N802
        if type(node.op) in BINOP_SWAPS and self._hit():
            node.op = BINOP_SWAPS[type(node.op)]()
        self.generic_visit(node)
        return node

    def visit_BoolOp(self, node: ast.BoolOp) -> ast.AST:  # noqa: N802
        if self._hit():
            node.op = ast.Or() if isinstance(node.op, ast.And) else ast.And()
        self.generic_visit(node)
        return node

    def visit_UnaryOp(self, node: ast.UnaryOp) -> ast.AST:  # noqa: N802
        if isinstance(node.op, ast.Not) and self._hit():
            self.generic_visit(node)
            return node.operand
        self.generic_visit(node)
        return node

    def visit_Constant(self, node: ast.Constant) -> ast.AST:  # noqa: N802
        if id(node) in self.docstrings:
            return node
        if isinstance(node.value, bool):
            if self._hit():
                return ast.copy_location(ast.Constant(not node.value), node)
        elif isinstance(node.value, int) and self._hit():
            return ast.copy_location(ast.Constant(node.value + 1), node)
        return node

    def visit_Return(self, node: ast.Return) -> ast.AST:  # noqa: N802
        mutable = node.value is not None and not (
            isinstance(node.value, ast.Constant) and node.value.value is None
        )
        if mutable and self._hit():
            return ast.copy_location(ast.Return(ast.Constant(None)), node)
        self.generic_visit(node)
        return node

    def visit_JoinedStr(self, node: ast.JoinedStr) -> ast.AST:  # noqa: N802
        return node


def _docstring_ids(tree: ast.AST) -> set[int]:
    ids = set()
    for n in ast.walk(tree):
        if isinstance(n, ast.FunctionDef | ast.ClassDef | ast.Module) and n.body:
            first = n.body[0]
            if isinstance(first, ast.Expr) and isinstance(first.value, ast.Constant):
                ids.add(id(first.value))
    return ids


def run_module(module: str, timeout: float) -> list[Mutant]:
    path = SRC / f"{module}.py"
    original = path.read_text(encoding="utf-8")
    collector = _Collector()
    collector.visit(ast.parse(original))
    mutants = [Mutant(module, line, op, desc) for line, op, desc in collector.sites]
    cmd = [
        sys.executable,
        "-m",
        "pytest",
        "-x",
        "-q",
        "-p",
        "no:cacheprovider",
        "-p",
        "no:randomly",
        *SUITES[module],
    ]
    try:
        for i, m in enumerate(mutants):
            if (module, m.line, m.description) in EQUIVALENT:
                m.status = "equivalent"
                continue
            tree = ast.parse(original)
            _Mutator(i, _docstring_ids(tree)).visit(tree)
            path.write_text(ast.unparse(ast.fix_missing_locations(tree)), encoding="utf-8")
            try:
                result = subprocess.run(
                    cmd,
                    cwd=ROOT,
                    capture_output=True,
                    timeout=timeout,
                    env={**__import__("os").environ, "HYPOTHESIS_PROFILE": "mutation"},
                )
                m.status = "killed" if result.returncode != 0 else "survived"
            except subprocess.TimeoutExpired:
                m.status = "timeout"
            print(f"{module}:{m.line:<4} {m.operator} {m.description:28} {m.status}", flush=True)
    finally:
        path.write_text(original, encoding="utf-8")
    return mutants


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--module", nargs="+", default=list(SUITES))
    ap.add_argument("--label", default="latest")
    ap.add_argument("--timeout", type=float, default=120)
    args = ap.parse_args()
    started = time.time()
    all_mutants: list[Mutant] = []
    for module in args.module:
        all_mutants += run_module(module, args.timeout)
    summary = {}
    for module in args.module + ["TOTAL"]:
        ms = [m for m in all_mutants if module in ("TOTAL", m.module)]
        killed = sum(m.status in ("killed", "timeout") for m in ms)
        scored = sum(m.status != "equivalent" for m in ms)
        summary[module] = {
            "mutants": len(ms),
            "killed": killed,
            "scored": scored,
            "equivalent": len(ms) - scored,
            "score": round(killed / scored, 4) if scored else None,
        }
    result = {
        "label": args.label,
        "seconds": round(time.time() - started),
        "summary": summary,
        "survivors": [asdict(m) for m in all_mutants if m.status == "survived"],
    }
    out = ROOT / "evidence" / "mutation" / f"{args.label}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
