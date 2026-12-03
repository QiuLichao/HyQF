"""Builds the two showcase stories: source -> circuit -> TDD -> contracted TDD.

Run from the repository root:

    python showcase/showcase.py
    python tools/render_dot.py showcase/figures

Outputs (showcase/figures):

* unitary_left.png / unitary_right.png        example 03, both programs
* unitary_gate_tdd.png                        TDD of the CX gate tensor
* unitary_final_tdd.png                       contracted TDD of the circuit
* measurement_left.png / measurement_right.png example 04, both programs
* measurement_tensor_tdd.png                  TDD of the measurement COPY tensor
* measurement_final_tdd.png                   contracted ensemble TDD (outcome kept)
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Circle, FancyBboxPatch

from hyqf.frontend.parser import parse_source
from hyqf.semantics.typecheck import TypeChecker
from hyqf.symbolic.rules import DEFAULT_RULES
from hyqf.verifier import check_equivalence
from hyqf.verifier.circuit import extract_circuit
from hyqf.verifier.dynamic import _contract, canonical_tensor, extract_dynamic
from hyqf.verifier.tdd_contract import build_network, contract_all
from hyqf.verifier.tdd_dot import to_dot
from hyqf.verifier.tdd_ops import apply_payload

EXAMPLES = ROOT / "examples" / "verification"
OUT = Path(__file__).resolve().parent / "figures"

BLUE = "#2f5d8a"
RED = "#b03a2e"
GREY = "#555555"


# --------------------------------------------------------------------------
# circuit drawing


def draw_circuit(path: Path, wires: list[str], columns: list[dict], title: str) -> None:
    count = len(columns)
    fig, ax = plt.subplots(figsize=(1.9 + 1.35 * count, 0.9 + 0.75 * len(wires)))
    ax.set_xlim(-1.1, count + 0.6)
    ax.set_ylim(-(len(wires) - 1) - 0.8, 0.9)
    ax.axis("off")

    for index, label in enumerate(wires):
        y = -index
        ax.plot([-0.45, count - 0.05], [y, y], color="black", lw=1.3, zorder=1)
        ax.text(-0.55, y, label, ha="right", va="center", fontsize=15, fontfamily="serif")

    meters: dict[str, tuple[float, float]] = {}
    for column, item in enumerate(columns):
        x = column + 0.5
        if "gates" in item:
            for label, wire in item["gates"]:
                _gate_box(ax, x, -wire, label)
        if "cx" in item:
            control, target = item["cx"]
            ax.plot([x, x], [-control, -target], color="black", lw=1.3, zorder=2)
            ax.add_patch(Circle((x, -control), 0.09, facecolor="black", edgecolor="black", zorder=3))
            ax.add_patch(Circle((x, -target), 0.22, facecolor="white", edgecolor="black", lw=1.3, zorder=3))
            ax.plot([x - 0.22, x + 0.22], [-target, -target], color="black", lw=1.3, zorder=4)
            ax.plot([x, x], [-target - 0.22, -target + 0.22], color="black", lw=1.3, zorder=4)
        if "measure" in item:
            wire, bit = item["measure"]
            _gate_box(ax, x, -wire, "M")
            if bit:
                meters[bit] = (x + 0.45, -wire)
                ax.text(x + 0.55, -wire + 0.28, f"$\\mathit{{{bit}}}$", fontsize=13, color=RED)
        if "cgate" in item:
            label, wire, bit = item["cgate"]
            _gate_box(ax, x, -wire, label, dashed=True)
            if bit in meters:
                start_x, start_y = meters[bit]
                end_x, end_y = x - 0.45, -wire
                ax.plot(
                    [start_x, end_x, end_x],
                    [start_y, start_y, end_y],
                    color=RED,
                    lw=1.1,
                    linestyle=(0, (3, 2)),
                    zorder=2,
                )

    ax.set_title(title, fontsize=12.5, color=GREY, pad=8)
    fig.savefig(path, dpi=220, bbox_inches="tight", facecolor="white")
    plt.close(fig)


def _gate_box(ax, x: float, y: float, label: str, *, dashed: bool = False) -> None:
    width, height = 0.72, 0.46
    ax.add_patch(
        FancyBboxPatch(
            (x - width / 2, y - height / 2),
            width,
            height,
            boxstyle="round,pad=0.03,rounding_size=0.05",
            facecolor="white",
            edgecolor=RED if dashed else BLUE,
            linewidth=1.4,
            linestyle=(0, (3, 2)) if dashed else "solid",
            zorder=3,
        )
    )
    ax.text(x, y, label, ha="center", va="center", fontsize=15, fontfamily="serif", zorder=4)


def draw_network(path: Path, tensors) -> None:
    """Sketch of the tensor network built before any contraction."""
    fig, ax = plt.subplots(figsize=(10.5, 4.4))
    ax.set_xlim(-2.0, 10.6)
    ax.set_ylim(-2.3, 2.3)
    ax.axis("off")

    boxes = [
        ("H(a)", (0, 2), 1.4, 1.25, BLUE),
        ("H(b)", (1, 3), 1.4, -1.25, BLUE),
        ("CX(a,b)", (2, 3, 4, 5), 5.3, 0.0, "#7a4a2b"),
        ("H(a)", (4, 6), 9.2, 1.25, BLUE),
        ("H(b)", (5, 7), 9.2, -1.25, BLUE),
    ]
    for name, labels, x, y, color in boxes:
        ax.add_patch(
            FancyBboxPatch(
                (x - 0.95, y - 0.42),
                1.9,
                0.84,
                boxstyle="round,pad=0.04,rounding_size=0.08",
                facecolor="white",
                edgecolor=color,
                linewidth=1.5,
                zorder=3,
            )
        )
        ax.text(x, y + 0.12, name, ha="center", va="center", fontsize=15, fontfamily="serif", zorder=4)
        ax.text(
            x,
            y - 0.24,
            "(" + ",".join(str(label) for label in labels) + ")",
            ha="center",
            va="center",
            fontsize=10,
            color=GREY,
            zorder=4,
        )

    edges = [
        ((2.35, 1.25), (4.35, 0.30), "2"),
        ((2.35, -1.25), (4.35, -0.30), "3"),
        ((6.25, 0.30), (8.25, 1.25), "4"),
        ((6.25, -0.30), (8.25, -1.25), "5"),
    ]
    for start, end, label in edges:
        ax.plot([start[0], end[0]], [start[1], end[1]], color="black", lw=1.2, zorder=2)
        t = 0.55
        label_x = start[0] + t * (end[0] - start[0])
        label_y = start[1] + t * (end[1] - start[1])
        ax.text(label_x, label_y + 0.18, label, ha="center", fontsize=12, color=RED)

    for y, label in ((1.25, "in0"), (-1.25, "in1")):
        ax.plot([-1.5, -0.95], [y, y], color="black", lw=1.2)
        ax.text(-1.65, y, label, ha="right", va="center", fontsize=12)
    for y, label in ((1.25, "out0"), (-1.25, "out1")):
        ax.plot([10.15, 10.7], [y, y], color="black", lw=1.2)
        ax.text(10.85, y, label, ha="left", va="center", fontsize=12)

    ax.set_title("tensor network before contraction (5 tensors, 5 TDDs)", fontsize=12.5, color=GREY)
    fig.savefig(path, dpi=220, bbox_inches="tight", facecolor="white")
    plt.close(fig)


# --------------------------------------------------------------------------
# example 03: pure unitary


def unitary_story() -> None:
    source = (EXAMPLES / "03_dv_cx_reversal.hyqf").read_text(encoding="utf-8")
    program = parse_source(source, file="03_dv_cx_reversal.hyqf")
    checked = TypeChecker().check(program)
    left = next(d for d in program.declarations if getattr(d, "name", "") == "left")

    draw_circuit(
        OUT / "unitary_left.png",
        ["a", "b"],
        [
            {"gates": [("H", 0), ("H", 1)]},
            {"cx": (0, 1)},
            {"gates": [("H", 0), ("H", 1)]},
        ],
        "left:  (H⊗H) · CX(a→b) · (H⊗H)",
    )
    draw_circuit(
        OUT / "unitary_right.png",
        ["a", "b"],
        [{"cx": (1, 0)}],
        "right:  CX(b→a)",
    )

    circuit = extract_circuit(left, checked.semantic_model, DEFAULT_RULES)
    tensors, inputs, outputs = build_network(circuit)
    print(f"[03] gates: {[(g.name, g.wires) for g in circuit.gates]}")
    for tensor in tensors:
        print(f"     tensor labels={tensor.labels} nodes={tensor.size}")

    cx_tensor = tensors[2]
    (OUT / "unitary_gate_tdd.dot").write_text(
        to_dot(cx_tensor.tdd, name="cx_gate", index_labels={2: "a", 3: "b", 4: "a'", 5: "b'"}),
        encoding="utf-8",
    )
    (OUT / "unitary_h_tdd.dot").write_text(
        to_dot(tensors[0].tdd, name="h_gate", index_labels={0: "a", 2: "a'"}),
        encoding="utf-8",
    )
    draw_network(OUT / "unitary_network.png", tensors)

    final = contract_all(tensors)
    names = {}
    for position, label in enumerate(inputs):
        names[label] = f"in{position}"
    for position, label in enumerate(outputs):
        names[label] = f"out{position}"
    (OUT / "unitary_final_tdd.dot").write_text(
        to_dot(final.tdd, name="unitary_final", index_labels=names), encoding="utf-8"
    )

    result = check_equivalence(source, "left", "right")
    print(f"[03] verdict={result.verdict.value} method={result.method}")
    print(f"     final TDD: labels={final.labels} nodes={final.size}")


# --------------------------------------------------------------------------
# example 04: measurement + branch


def measurement_story() -> None:
    source = (EXAMPLES / "04_dv_deferred_measurement.hyqf").read_text(encoding="utf-8")
    program = parse_source(source, file="04_dv_deferred_measurement.hyqf")
    checked = TypeChecker().check(program)
    declarations = {d.name: d for d in program.declarations if hasattr(d, "name")}

    draw_circuit(
        OUT / "measurement_left.png",
        ["q", "t"],
        [{"measure": (0, "c")}, {"cgate": ("X", 1, "c")}],
        "left:  measure q → c, then X(t) if c",
    )
    draw_circuit(
        OUT / "measurement_right.png",
        ["q", "t"],
        [{"cx": (0, 1)}, {"measure": (0, None)}],
        "right:  CX(q,t), then measure q",
    )

    dynamic = extract_dynamic(declarations["left"], checked.semantic_model)
    measurement = dynamic.tensors[0]
    (OUT / "measurement_tensor_tdd.dot").write_text(
        to_dot(measurement.tdd, name="measurement_copy", index_labels={0: "x", 2: "y", 3: "c"}),
        encoding="utf-8",
    )

    final = contract_all(list(dynamic.tensors), observable=frozenset(dynamic.outcomes))
    canonical = canonical_tensor(dynamic, final)
    names = {0: "in0", 1: "in1", 2: "out0", 3: "out1", 4: "c"}
    (OUT / "measurement_left_tdd.dot").write_text(
        to_dot(canonical, name="measurement_left", index_labels=names), encoding="utf-8"
    )

    right_dynamic = extract_dynamic(declarations["right"], checked.semantic_model)
    right_final = contract_all(
        list(right_dynamic.tensors), observable=frozenset(right_dynamic.outcomes)
    )
    right_canonical = canonical_tensor(right_dynamic, right_final)
    (OUT / "measurement_right_tdd.dot").write_text(
        to_dot(right_canonical, name="measurement_right", index_labels=names), encoding="utf-8"
    )
    print(f"[04] left  canonical TDD nodes={canonical.size}")
    print(f"[04] right canonical TDD nodes={right_canonical.size}")

    result = check_equivalence(source, "left", "right")
    print(f"[04] verdict={result.verdict.value} method={result.method}")


CV_SOURCE = """
qfunc left(q: Qubit, m: Qumode) -> (Qubit, Qumode) {
    let q = H(q);
    let (q, c) = measure_z(q);
    if (bool(c)) { let m = D(1.0j, m); }
    return (q, m);
}
qfunc right(q: Qubit, m: Qumode) -> (Qubit, Qumode) {
    let q = H(q);
    let (q, c) = measure_z(q);
    if (bool(c)) { let m = D(1.0j, m); }
    return (q, m);
}
"""


def cv_story() -> None:
    program = parse_source(CV_SOURCE, file="cv.hyqf")
    checked = TypeChecker().check(program)
    declarations = {d.name: d for d in program.declarations if hasattr(d, "name")}
    dynamic = extract_dynamic(declarations["left"], checked.semantic_model)
    final = _contract(list(dynamic.tensors), frozenset(dynamic.outcomes))
    tdd = apply_payload(final.tdd, dynamic.cv) if len(dynamic.cv) else final.tdd
    (OUT / "cv_conditional_tdd.dot").write_text(
        to_dot(tdd, name="cv_demo", index_labels={0: "q_in", 2: "q_out", 3: "c"}),
        encoding="utf-8",
    )
    result = check_equivalence(CV_SOURCE, "left", "right")
    print(f"[cv] verdict={result.verdict.value} method={result.method} nodes={final.size}")


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    unitary_story()
    measurement_story()
    cv_story()
    print("figures in", OUT)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
