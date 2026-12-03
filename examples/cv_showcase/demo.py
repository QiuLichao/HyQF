"""CV showcase: one folder per case, with each program next to its TDD.

Layout:

    cases/<NN_name>/
        left.hyqf / right.hyqf      the two programs
        left.dot / left.png         TDD of left
        right.dot / right.png       TDD of right
        verdict.txt                 verdict, method, shape comparison

Run from the repository root:

    python examples/cv_showcase/demo.py
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from hyqf.frontend.parser import parse_source
from hyqf.semantics.typecheck import TypeChecker
from hyqf.verifier import check_equivalence
from hyqf.verifier.circuit import UnsupportedCircuit
from hyqf.verifier.dynamic import _canonical_order, _contract, extract_dynamic
from hyqf.verifier.tdd_dot import to_dot
from hyqf.verifier.tdd_equiv import same_shape
from hyqf.verifier.tdd_ops import apply_payload, reorder_with_payloads
from tools.render_dot import find_dot, render_one

CASES = Path(__file__).resolve().parent / "cases"
DPI = 220


def canonical(program, final, tdd):
    order = _canonical_order(program, final)
    return reorder_with_payloads(tdd, order)


def label_names(program) -> dict[int, str]:
    names: dict[int, str] = {}
    position = 0
    for index in range(len(program.inputs)):
        names[position] = f"in{index}"
        position += 1
    for index in range(len(program.outputs)):
        names[position] = f"out{index}"
        position += 1
    for index in range(len(program.outcomes)):
        names[position] = "c" if len(program.outcomes) == 1 else f"c{index}"
        position += 1
    return names


def build(declaration, checked):
    program = extract_dynamic(declaration, checked.semantic_model)
    final = _contract(list(program.tensors), frozenset(program.outcomes))
    tdd = apply_payload(final.tdd, program.cv) if len(program.cv) else final.tdd
    return program, final, tdd


def main() -> int:
    dot = find_dot()
    if dot is None:
        print("warning: Graphviz 'dot' not found; .dot files are written but not rendered")
    for case in sorted(path for path in CASES.iterdir() if path.is_dir()):
        left_source = (case / "left.hyqf").read_text(encoding="utf-8")
        right_source = (case / "right.hyqf").read_text(encoding="utf-8")
        source = left_source + "\n" + right_source
        result = check_equivalence(source, "left", "right")

        notes = [
            f"verdict: {result.verdict.value}",
            f"method: {result.method or '-'}",
            f"reason: {result.reason or '-'}",
        ]
        try:
            program = parse_source(source, file=case.name)
            checked = TypeChecker().check(program)
            declarations = {d.name: d for d in program.declarations if hasattr(d, "name")}
            canonical_tdds = {}
            for side in ("left", "right"):
                dynamic, final, tdd = build(declarations[side], checked)
                tdd = canonical(dynamic, final, tdd)
                canonical_tdds[side] = tdd
                dot_path = case / f"{side}.dot"
                dot_path.write_text(
                    to_dot(tdd, name=f"{case.name}_{side}", index_labels=label_names(dynamic)),
                    encoding="utf-8",
                )
                if dot is not None:
                    error = render_one(dot, dot_path, case / f"{side}.png", DPI)
                    if error:
                        notes.append(f"{side} render: {error}")
            notes.append(
                "shape: " + ("same" if same_shape(canonical_tdds["left"], canonical_tdds["right"]) else "different")
            )
            notes.append(f"left nodes: {canonical_tdds['left'].size}")
            notes.append(f"right nodes: {canonical_tdds['right'].size}")
        except UnsupportedCircuit as error:
            notes.append(f"tdd: not built ({error})")

        (case / "verdict.txt").write_text("\n".join(notes) + "\n", encoding="utf-8")
        print(f"{case.name:26s} {result.verdict.value:14s} " + " ".join(notes[3:]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
