from hyqf.frontend.parser import parse_source
from hyqf.semantics.typecheck import TypeChecker
from hyqf.symbolic.rules import DEFAULT_RULES
from hyqf.verifier.circuit import extract_circuit
from hyqf.verifier.tdd_contract import build_network, contract_all
from hyqf.verifier.tdd_dot import to_dot

source = """
qfunc demo(q0: Qubit, q1: Qubit) -> (Qubit, Qubit) {
    let q0 = H(q0);
    let (q0, q1) = CX(q0, q1);
    return (q0, q1);
}
"""
program = parse_source(source, file="my.hyqf")          # ① 解析
checked = TypeChecker().check(program)                  # ② 类型 + 所有权
circuit = extract_circuit(program.declarations[0],      # ③ 拍平成门序列
                          checked.semantic_model, DEFAULT_RULES)
tensors, inputs, outputs = build_network(circuit)       # ④ 建张量网络
final = contract_all(tensors)                           # ⑤ 收缩成 TDD
print(final.labels, final.size)

names = {**{l: f"in{i}" for i, l in enumerate(inputs)},
         **{l: f"out{i}" for i, l in enumerate(outputs)}}
open("my_tdd.dot", "w", encoding="utf-8").write(
    to_dot(final.tdd, index_labels=names))