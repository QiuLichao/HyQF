"""目标用例集的守护测试。

这些文件是"验证器最终应该能判定"的目标，不是当前能力的断言：
只锁定三件长期稳定的事——

1. 每个用例都能被前端解析并通过类型/所有权检查；
2. 清单与文件一一对应；
3. 已经能判的直线酉用例保持通过，护栏用例永远不会被判成"等价"。
"""
import json
from pathlib import Path

import pytest

from hyqf.frontend.parser import parse_source
from hyqf.semantics.typecheck import TypeChecker
from hyqf.verifier import Verdict, check_equivalence


EXAMPLES = Path(__file__).resolve().parents[1] / "examples" / "verification"
MANIFEST = json.loads((EXAMPLES / "expected.json").read_text(encoding="utf-8"))
CASES = MANIFEST["cases"]


def _source(case) -> str:
    return (EXAMPLES / case["file"]).read_text(encoding="utf-8")


@pytest.mark.parametrize("case", CASES, ids=[case["file"] for case in CASES])
def test_example_parses_and_typechecks(case):
    program = parse_source(_source(case), file=case["file"])
    TypeChecker().check(program)
    names = {declaration.name for declaration in program.declarations}
    assert case["left"] in names
    assert case["right"] in names


def test_manifest_covers_every_example_file():
    files = {path.name for path in EXAMPLES.glob("*.hyqf")}
    assert {case["file"] for case in CASES} == files


@pytest.mark.parametrize(
    "name",
    [
        "00_dv_identity",
        "01_dv_rotation_add",
        "02_dv_conjugation",
        "03_dv_cx_reversal",
    ],
)
def test_straight_line_examples_are_already_proved(name):
    case = next(entry for entry in CASES if entry["file"] == f"{name}.hyqf")
    result = check_equivalence(_source(case), case["left"], case["right"])

    assert result.verdict is Verdict.EQUIVALENT


def test_guard_pair_is_never_reported_equivalent():
    case = next(entry for entry in CASES if entry["file"] == "15_guard_not_equivalent.hyqf")
    result = check_equivalence(_source(case), case["left"], case["right"])

    assert result.verdict is not Verdict.EQUIVALENT
