"""HyQF -> TDD 收缩 -> DOT -> 图 的完整演示（只含 DV 门，不含测量）。

流程（与 Hong 2021 / Larsen 2024 的建模一致）：

    HyQF 源码
      │  parse + TypeChecker + extract_circuit    得到直线酉电路
      ▼
    Circuit(gates, outputs)
      │  build_network：每个门一个张量，线切成 segment，共享 segment 即相连
      ▼
    Tensor 列表
      │  contract_all：两两相乘 + 对共享索引求和（TDD 上的 mul / sum_out）
      ▼
    最终 TDD
      │  to_dot
      ▼
    .dot  →  tools/render_dot.py  →  .png / .svg

用法：
    python examples/tdd_figures/contract_demo.py
    python tools/render_dot.py examples/tdd_figures/figures/contraction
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
from hyqf.verifier.circuit import extract_circuit
from hyqf.verifier.matrix import effective_unitary
from hyqf.verifier.tdd_contract import build_network, contract
from hyqf.verifier.tdd_dot import to_dot
from hyqf.symbolic.rules import DEFAULT_RULES

SOURCE = """
qfunc demo(q0: Qubit, q1: Qubit) -> (Qubit, Qubit) {
    let q0 = H(q0);
    let (q0, q1) = CX(q0, q1);
    let q1 = RZ(0.5, q1);
    return (q0, q1);
}
"""

OUT_DIR = Path(__file__).resolve().parent / "figures" / "contraction"


def main() -> int:
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    program = parse_source(SOURCE, file="contract_demo.hyqf")
    checked = TypeChecker().check(program)
    circuit = extract_circuit(program.declarations[0], checked.semantic_model, DEFAULT_RULES)
    print("电路:", [(gate.name, gate.wires) for gate in circuit.gates])

    tensors, inputs, outputs = build_network(circuit)
    print(f"外部输入标签: {inputs}   外部输出标签: {outputs}")
    print("初始张量:")
    for index, tensor in enumerate(tensors):
        print(f"  T{index}: labels={tensor.labels} nodes={tensor.size}")

    # 逐步收缩，每步存一张图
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
        before = (work[i].size, work[j].size)
        merged = contract(work[i], work[j])
        print(
            f"步骤 {step + 1}: {work[i].labels} ⊗ {work[j].labels} 沿 {shared} 收缩  "
            f"节点 {before[0]} + {before[1]} -> {merged.size}，剩余标签 {merged.labels}"
        )
        path = OUT_DIR / f"step{step + 1}.dot"
        path.write_text(to_dot(merged.tdd, name=f"step{step + 1}"), encoding="utf-8")
        for index in sorted((i, j), reverse=True):
            work.pop(index)
        work.append(merged)
        step += 1

    final = work[0]
    print(f"最终 TDD: labels={final.labels} nodes={final.size} weight={final.tdd.weight:.6g}")

    # 最终图：把外部标签换成可读名字
    names = {}
    for wire, label in enumerate(inputs):
        names[label] = f"in{wire}"
    for wire, label in enumerate(outputs):
        names[label] = f"out{wire}"
    (OUT_DIR / "final.dot").write_text(
        to_dot(final.tdd, name="final", index_labels=names), encoding="utf-8"
    )

    # 与矩阵引擎交叉验证
    unitary = effective_unitary(circuit)
    labels = final.labels
    max_error = 0.0
    for bits in itertools.product((0, 1), repeat=len(labels)):
        assignment = [0] * (max(labels) + 1)
        for label, bit in zip(labels, bits):
            assignment[label] = bit
        value = final.tdd.evaluate(assignment)
        in_bits = [assignment[label] for label in inputs]
        out_bits = [assignment[label] for label in outputs]
        row = 0
        for bit in out_bits:
            row = (row << 1) | bit
        column = 0
        for bit in in_bits:
            column = (column << 1) | bit
        max_error = max(max_error, abs(value - unitary[row][column]))
    print(f"与矩阵引擎的最大偏差: {max_error:.3e}")
    print(f"图写入 {OUT_DIR}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
