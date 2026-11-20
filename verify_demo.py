from hyqf.verifier import check_equivalence


SOURCE = """
qfunc twice_h(q: Qubit) -> Qubit {
    let q = H(q);
    let q = H(q);
    return q;
}

qfunc identity(q: Qubit) -> Qubit {
    return q;
}

qfunc merged_rz(q: Qubit) -> Qubit {
    let q = RZ(0.25, q);
    let q = RZ(0.25, q);
    return q;
}

qfunc single_rz(q: Qubit) -> Qubit {
    let q = RZ(0.5, q);
    return q;
}

qfunc conjugated(q: Qubit) -> Qubit {
    let q = X(q);
    let q = RZ(0.3, q);
    let q = X(q);
    return q;
}

qfunc negated(q: Qubit) -> Qubit {
    let q = RZ(-0.3, q);
    return q;
}

qfunc full_turn(q: Qubit) -> Qubit {
    let q = RZ(6.283185307179586, q);
    return q;
}

qfunc h_then_x(q: Qubit) -> Qubit {
    let q = H(q);
    let q = X(q);
    return q;
}

qfunc x_then_h(q: Qubit) -> Qubit {
    let q = X(q);
    let q = H(q);
    return q;
}

qfunc measured(q: Qubit) -> (Qubit, Bit) {
    let (q, c) = measure_z(q);
    return (q, c);
}

qfunc measured_too(q: Qubit) -> (Qubit, Bit) {
    let (q, c) = measure_z(q);
    return (q, c);
}
"""


EXAMPLES = [
    ("twice_h", "identity", "H 做两次 = 恒等（规则层直接证明）"),
    ("merged_rz", "single_rz", "RZ(0.25)+RZ(0.25) = RZ(0.5)（规则层直接证明）"),
    ("conjugated", "negated", "X RZ(0.3) X = RZ(-0.3)（规则层证不了，矩阵层证明）"),
    ("full_turn", "identity", "RZ(2π) = -I，只差全局相位"),
    ("h_then_x", "x_then_h", "H 和 X 换顺序，确实不等价"),
    ("measured", "measured_too", "带测量：不在可验证子集内"),
]


def main() -> None:
    for index, (left, right, note) in enumerate(EXAMPLES, start=1):
        result = check_equivalence(SOURCE, left, right)
        print("=" * 78)
        print(f"例子 {index}：{left}  vs  {right}")
        print(f"说明：{note}")
        print(f"结论：{result.verdict.value}    判定方式：{result.method or '-'}")
        print("-" * 78)
        print(result.report())
        print()


if __name__ == "__main__":
    main()
