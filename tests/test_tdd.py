import math

from hyqf.verifier.tdd import build_tensor
from hyqf.verifier.tdd_dot import format_weight, to_dot
from hyqf.verifier.tdd_ops import mul, relabel, sum_out

S = 1.0 / math.sqrt(2.0)


def test_mul_and_sum_out_give_the_canonical_identity():
    h = build_tensor((2, 2), {(0, 0): S, (0, 1): S, (1, 0): S, (1, 1): -S})
    h_shifted = relabel(h, {0: 1, 1: 2})
    composed = sum_out(mul(h, h_shifted), 1)
    identity = relabel(
        build_tensor((2, 2), {(0, 0): 1.0, (1, 1): 1.0}), {0: 0, 1: 2}
    )

    assert composed.same(identity, 1e-9)


def test_h_gate_tdd_reads_back_every_entry():
    tdd = build_tensor((2, 2), {(0, 0): S, (0, 1): S, (1, 0): S, (1, 1): -S})

    assert tdd.size == 2
    for assignment, expected in {
        (0, 0): S,
        (0, 1): S,
        (1, 0): S,
        (1, 1): -S,
    }.items():
        assert abs(tdd.evaluate(assignment) - expected) < 1e-12


def test_identity_tdd_has_three_nodes():
    tdd = build_tensor((2, 2), {(0, 0): 1.0, (1, 1): 1.0})

    assert tdd.size == 3
    assert tdd.evaluate((0, 0)) == 1.0
    assert tdd.evaluate((1, 1)) == 1.0
    assert tdd.evaluate((0, 1)) == 0.0
    assert tdd.evaluate((1, 0)) == 0.0


def test_measurement_copy_tensor_is_canonical():
    tdd = build_tensor((2, 2, 2), {(0, 0, 0): 1.0, (1, 1, 1): 1.0})

    assert tdd.size == 5
    assert tdd.evaluate((0, 0, 0)) == 1.0
    assert tdd.evaluate((1, 1, 1)) == 1.0
    assert tdd.evaluate((0, 1, 0)) == 0.0
    assert tdd.evaluate((1, 0, 1)) == 0.0


def test_dot_marks_zero_and_one_successors_and_omits_unit_weights():
    tdd = build_tensor((2, 2), {(0, 0): S, (0, 1): S, (1, 0): S, (1, 1): -S})
    dot = to_dot(tdd)

    assert "style=dotted" in dot
    assert "style=solid" in dot
    assert "xlabel=" in dot
    assert "-1" in dot
    assert "1/√2" in dot
    assert "<O>" not in dot
    # 全局权重用 entry 的 xlabel；边上的权重用 label（不再漂浮）
    assert dot.count("xlabel=") == 1
    assert "label=<<FONT FACE=\"Cambria\" POINT-SIZE=\"15\">-1</FONT>>" in dot


def test_ascii_sqrt_style_is_available():
    tdd = build_tensor((2, 2), {(0, 0): S, (0, 1): S, (1, 0): S, (1, 1): -S})
    dot = to_dot(tdd, sqrt_style="ascii")

    assert "1/sqrt(2)" in dot
    assert "<O>" not in dot


def test_dot_skips_zero_weight_branches():
    tdd = build_tensor((2, 2), {(0, 0): 1.0, (1, 1): 1.0})
    dot = to_dot(tdd)

    # 恒等张量里只有两条非零边，其余分支不画
    edge_lines = [line for line in dot.splitlines() if "->" in line and "entry" not in line]
    assert len(edge_lines) == 4  # 2 条从根出发 + 2 条从两个子节点出发


def test_weight_formatting_uses_readable_forms():
    assert format_weight(complex(1, 0)) == "1"
    assert format_weight(complex(-1, 0)) == "-1"
    assert format_weight(complex(0, 1)) == "i"
    assert format_weight(complex(S, 0)) == "1/√2"
    assert format_weight(complex(0.3, 0)) == "0.3"
