"""几个由浅入深的 TDD 收缩示例。

每个例子都：
  1. 解析 HyQF 电路，抽出直线门序列；
  2. 建张量网络（门 = 张量，线 = segment）；
  3. 逐步收缩，打印每一步的标签、共享索引、节点数；
  4. 把每一步写成 .dot，最终结果与矩阵引擎逐项对比。

用法：
    python examples/tdd_figures/contraction_examples.py
    python tools/render_dot.py examples/tdd_figures/figures/contraction_examples
"""
from __future__ import annotations

import itertools
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from hyqf.frontend.parser import parse_source
from hyqf.semantics.typecheck import TypeChecker
from hyqf.symbolic.rules import DEFAULT_RULES
from hyqf.verifier.circuit import extract_circuit
from hyqf.verifier.matrix import effective_unitary
from hyqf.verifier.tdd_contract import build_network, contract
from hyqf.verifier.tdd_dot import to_dot

OUT_DIR = Path(__file__).resolve().parent / "figures" / "contraction_examples"

CASES: dict[str, str] = {
    "A_single_qubit": """
qfunc demo(q: Qubit) -> Qubit {
    let q = H(q);
    let q = X(q);
    return q;
}
""",
    "B_parallel_then_cx": """
qfunc demo(a: Qubit, b: Qubit) -> (Qubit, Qubit) {
    let a = H(a);
    let b = H(b);
    let (a, b) = CX(a, b);
    return (a, b);
}
""",
    "C_chain_h_cx_rz": """
qfunc demo(q0: Qubit, q1: Qubit) -> (Qubit, Qubit) {
    let q0 = H(q0);
    let (q0, q1) = CX(q0, q1);
    let q1 = RZ(0.5, q1);
    return (q0, q1);
}
""",
    "D_ghz_three_qubits": """
qfunc demo(q0: Qubit, q1: Qubit, q2: Qubit) -> (Qubit, Qubit, Qubit) {
    let q0 = H(q0);
    let (q0, q1) = CX(q0, q1);
    let (q1, q2) = CX(q1, q2);
    return (q0, q1, q2);
}
""",
}


def dense_matrix(final, inputs, outputs):
    """把最终 TDD 读成矩阵（行 = 输出，列 = 输入）。"""
    in_bits = len(inputs)
    out_bits = len(outputs)
    rows = 1 << out_bits
    columns = 1 << in_bits
    matrix = [[0j] * columns for _ in range(rows)]
    size = max(final.labels) + 1
    for bits in itertools.product((0, 1), repeat=len(final.labels)):
        assignment = [0] * size
        for label, bit in zip(final.labels, bits):
            assignment[label] = bit
        row = 0
        for label in outputs:
            row = (row << 1) | assignment[label]
        column = 0
        for label in inputs:
            column = (column << 1) | assignment[label]
        matrix[row][column] = final.tdd.evaluate(assignment)
    return matrix


def show_matrix(matrix):
    for row in matrix:
        print("    [" + ", ".join(f"{value.real:+.3f}{value.imag:+.3f}j" for value in row) + "]")


def run_case(name: str, source: str) -> None:
    program = parse_source(source, file=f"{name}.hyqf")
    checked = TypeChecker().check(program)
    circuit = extract_circuit(program.declarations[0], checked.semantic_model, DEFAULT_RULES)

    print("=" * 72)
    print(f"例子 {name}")
    print("  门序列:", [(gate.name, gate.wires) for gate in circuit.gates])

    tensors, inputs, outputs = build_network(circuit)
    print(f"  外部输入 {inputs}，外部输出 {outputs}")
    for index, tensor in enumerate(tensors):
        print(f"  T{index}: labels={tensor.labels} nodes={tensor.size}")

    case_dir = OUT_DIR / name
    case_dir.mkdir(parents=True, exist_ok=True)

    work = list(tensors)
    step = 0
    while len(work) > 1:
        chosen = None
        for i in range(len(work)):
            for j in range(i + 1, len(work)):
                if set(work[i].labels) & set(work[j].labels):
                    chosen = (i, j)
                    break
            if chosen:
                break
        if chosen is None:
            chosen = (0, 1)
        i, j = chosen
        shared = sorted(set(work[i].labels) & set(work[j].labels))
        left, right = work[i], work[j]
        merged = contract(left, right)
        kind = "张量积（无共享索引）" if not shared else f"沿 {shared} 收缩"
        print(
            f"  步骤 {step + 1}: {left.labels} ⊗ {right.labels} — {kind}，"
            f"节点 {left.size} + {right.size} → {merged.size}，剩余 {merged.labels}"
        )
        (case_dir / f"step{step + 1}.dot").write_text(
            to_dot(merged.tdd, name=f"{name}_step{step + 1}"), encoding="utf-8"
        )
        for index in sorted((i, j), reverse=True):
            work.pop(index)
        work.append(merged)
        step += 1

    final = work[0]
    print(f"  最终: labels={final.labels} nodes={final.size} weight={final.tdd.weight:.6g}")
    names = {}
    for wire, label in enumerate(inputs):
        names[label] = f"in{wire}"
    for wire, label in enumerate(outputs):
        names[label] = f"out{wire}"
    (case_dir / "final.dot").write_text(
        to_dot(final.tdd, name=f"{name}_final", index_labels=names), encoding="utf-8"
    )

    matrix = dense_matrix(final, inputs, outputs)
    print("  最终矩阵:")
    show_matrix(matrix)

    unitary = effective_unitary(circuit)
    error = max(
        abs(matrix[row][column] - unitary[row][column])
        for row in range(len(matrix))
        for column in range(len(matrix[0]))
    )
    print(f"  与矩阵引擎的最大偏差: {error:.3e}")


def main() -> int:
    for name, source in CASES.items():
        run_case(name, source)
        print()
    print("图写入", OUT_DIR)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
