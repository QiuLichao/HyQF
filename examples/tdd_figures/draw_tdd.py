"""把 TDD 画成论文里那种样式（无额外依赖，只用 matplotlib）。

用法：
    python examples/tdd_figures/draw_tdd.py

生成（与 Graphviz 版并列，文件名以 _mpl 结尾）：
    examples/tdd_figures/figures/h_gate_mpl.png
    examples/tdd_figures/figures/identity_mpl.png
    examples/tdd_figures/figures/measurement_copy_mpl.png

画图约定（与 Hong et al. 2021 一致）：
  * 圆圈 = 节点，里面写索引；
  * 虚线 = 0-successor（low），实线 = 1-successor（high）；
  * 权重写在边上，权重 1 省略；
  * 全局权重只标在根的入边上；
  * 权重为 0 的分支不画（缺失路径即取值 0）；
  * 共享子图只画一份（TDD 是 DAG，不是树）。
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.patches import Circle, FancyArrowPatch

RADIUS = 0.26


@dataclass(frozen=True)
class Node:
    name: str
    x: float
    y: float
    label: str


def draw(
    nodes: list[Node],
    edges: list[tuple[str, str, int, str]],
    terminal: tuple[float, float, str],
    path: str,
    root_weight: str | None = None,
) -> None:
    """edges: (源节点名, 目标节点名或 'T', bit, 权重文本)。"""
    positions = {node.name: (node.x, node.y) for node in nodes}
    labels = {node.name: node.label for node in nodes}

    figure, axes = plt.subplots(figsize=(4.8, 4.8), dpi=220)
    axes.set_aspect("equal")
    axes.axis("off")

    for node in nodes:
        axes.add_patch(Circle((node.x, node.y), RADIUS, fc="white", ec="black", lw=1.3, zorder=3))
        axes.text(node.x, node.y, node.label, ha="center", va="center", fontsize=12, zorder=4)

    terminal_x, terminal_y, terminal_label = terminal
    axes.add_patch(
        Circle((terminal_x, terminal_y), RADIUS, fc="#eeeeee", ec="black", lw=1.3, zorder=3)
    )
    axes.text(terminal_x, terminal_y, terminal_label, ha="center", va="center", fontsize=12, zorder=4)

    for source, target, bit, weight in edges:
        x1, y1 = positions[source]
        x2, y2 = (terminal_x, terminal_y) if target == "T" else positions[target]
        curvature = 0.20 if bit == 0 else -0.20
        axes.add_patch(
            FancyArrowPatch(
                (x1, y1),
                (x2, y2),
                connectionstyle=f"arc3,rad={curvature}",
                arrowstyle="-",
                lw=1.2,
                linestyle=(0, (1.4, 2.0)) if bit == 0 else "solid",
                color="black",
                shrinkA=13,
                shrinkB=13,
                zorder=2,
            )
        )
        if weight not in {"", "1"}:
            dx, dy = x2 - x1, y2 - y1
            length = math.hypot(dx, dy) or 1.0
            offset_x, offset_y = -dy / length, dx / length
            sign = 1 if curvature > 0 else -1
            axes.text(
                x1 + dx * 0.55 + offset_x * 0.42 * sign,
                y1 + dy * 0.55 + offset_y * 0.42 * sign,
                weight,
                fontsize=11,
                ha="center",
                va="center",
                zorder=5,
            )

    if root_weight is not None:
        root_x, root_y = positions["root"]
        axes.annotate(
            root_weight,
            xy=(root_x, root_y + RADIUS),
            xytext=(root_x, root_y + 0.95),
            ha="center",
            va="center",
            fontsize=11,
            arrowprops=dict(arrowstyle="->", lw=1.1),
        )

    axes.legend(
        handles=[
            Line2D([0], [0], color="black", linestyle=(0, (1.4, 2.0)), lw=1.2, label="0-successor (low)"),
            Line2D([0], [0], color="black", linestyle="solid", lw=1.2, label="1-successor (high)"),
        ],
        loc="lower center",
        bbox_to_anchor=(0.5, -0.06),
        frameon=False,
        fontsize=9,
        ncol=2,
    )
    axes.margins(0.20)
    figure.savefig(path, bbox_inches="tight", facecolor="white")
    plt.close(figure)
    print("wrote", path)


def main() -> None:
    out_dir = Path(__file__).resolve().parent / "figures"
    out_dir.mkdir(parents=True, exist_ok=True)

    # H 门：根 x1 带全局权重 1/sqrt(2)，low 直接到 terminal，high 到 x2
    draw(
        nodes=[Node("root", 0.0, 0.0, "x1"), Node("x2", 1.6, -1.35, "x2")],
        edges=[
            ("root", "T", 0, "1"),
            ("root", "x2", 1, "1"),
            ("x2", "T", 0, "1"),
            ("x2", "T", 1, "-1"),
        ],
        terminal=(0.0, -2.7, "1"),
        path=str(out_dir / "h_gate_mpl.png"),
        root_weight="1/sqrt(2)",
    )

    # 恒等（H;H 的收缩结果）
    draw(
        nodes=[
            Node("root", 0.0, 0.0, "x_in"),
            Node("o0", -1.5, -1.35, "x_out"),
            Node("o1", 1.5, -1.35, "x_out"),
        ],
        edges=[
            ("root", "o0", 0, "1"),
            ("root", "o1", 1, "1"),
            ("o0", "T", 0, "1"),
            ("o1", "T", 1, "1"),
        ],
        terminal=(0.0, -2.7, "1"),
        path=str(out_dir / "identity_mpl.png"),
    )

    # 测量 COPY 张量 delta_{c,x,y}
    draw(
        nodes=[
            Node("root", 0.0, 0.0, "c"),
            Node("x0", -1.7, -1.45, "x"),
            Node("x1", 1.7, -1.45, "x"),
            Node("y0", -1.7, -2.9, "y"),
            Node("y1", 1.7, -2.9, "y"),
        ],
        edges=[
            ("root", "x0", 0, "1"),
            ("root", "x1", 1, "1"),
            ("x0", "y0", 0, "1"),
            ("x1", "y1", 1, "1"),
            ("y0", "T", 0, "1"),
            ("y1", "T", 1, "1"),
        ],
        terminal=(0.0, -4.35, "1"),
        path=str(out_dir / "measurement_copy_mpl.png"),
    )


if __name__ == "__main__":
    main()
