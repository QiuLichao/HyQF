"""从张量生成 TDD，再导出 Graphviz DOT。

用法：
    python examples/tdd_figures/render.py          # 竖版（TB）
    python examples/tdd_figures/render.py --lr     # 额外生成横版（LR）

输出到 examples/tdd_figures/figures/，文件名即图名。
之后用 tools/render_dot.py 把 .dot 渲染成图片：

    python tools/render_dot.py examples/tdd_figures/figures
"""
from __future__ import annotations

import argparse
import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from hyqf.verifier.tdd import build_tensor
from hyqf.verifier.tdd_dot import to_dot

OUT_DIR = Path(__file__).resolve().parent / "figures"
S = 1.0 / math.sqrt(2.0)

TENSORS: dict[str, tuple[tuple[int, ...], dict[tuple[int, ...], complex]]] = {
    "h_gate": ((2, 2), {(0, 0): S, (0, 1): S, (1, 0): S, (1, 1): -S}),
    "identity": ((2, 2), {(0, 0): 1.0, (1, 1): 1.0}),
    "measurement_copy": ((2, 2, 2), {(0, 0, 0): 1.0, (1, 1, 1): 1.0}),
}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--lr", action="store_true", help="also emit the left-to-right variant")
    args = parser.parse_args(argv)

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    layouts = [("TB", "")] + ([("LR", "_lr")] if args.lr else [])

    for name, (shape, values) in TENSORS.items():
        tdd = build_tensor(shape, values)
        for rankdir, suffix in layouts:
            path = OUT_DIR / f"{name}{suffix}.dot"
            path.write_text(to_dot(tdd, rankdir=rankdir, name=name), encoding="utf-8")
            print(f"wrote {path}")
        print(f"  {name}: {tdd.size} nodes, global weight {tdd.weight:.6g}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
