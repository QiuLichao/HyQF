"""Export a TDD to Graphviz DOT.

The exporter applies the drawing conventions of the TDD papers:

* circles carry only the index (italic, with a subscript), the terminal is a
  filled circle labelled 1;
* the 0-successor (``low``) is dotted, the 1-successor (``high``) is solid;
* edge weights are written only when they are not 1;
* zero-weight branches are not drawn at all;
* shared subgraphs are drawn once (the TDD is a DAG);
* the global weight is drawn as an entry point above the root.

Rendering notes (learned the hard way):

* ``rankdir=TB`` is the default: the paper-style vertical layout, and it
  avoids the long-edge crossing that ``LR`` produces for chain-like TDDs;
* ``splines=spline`` lets Graphviz route the edge *through* its label, so a
  weight sits on its own edge instead of floating between two edges;
* radicals are written as the bare glyph ``√2`` (no overline); use
  ``sqrt_style="ascii"`` for ``sqrt(2)`` when the glyph is unavailable;
* ``Cambria`` is the default font because it is an academic serif that
  Pango actually resolves on Windows (``Times New Roman`` triggers a
  fallback to Sans there);
* Graphviz chokes on a UTF-8 BOM, so write the text without one.
"""
from __future__ import annotations

from collections import Counter

from hyqf.verifier.tdd import TERMINAL, CvLeaf, Tdd, TddNode

DEFAULT_FONT = "Cambria"

SQRT2 = 1.4142135623730951
INV_SQRT2 = 0.7071067811865476

PRETTY_WEIGHTS: tuple[tuple[complex, str], ...] = (
    (complex(1, 0), "1"),
    (complex(-1, 0), "-1"),
    (complex(0, 1), "i"),
    (complex(0, -1), "-i"),
    (complex(0.5, 0), "1/2"),
    (complex(INV_SQRT2, 0), "1/√2"),
    (complex(-INV_SQRT2, 0), "-1/√2"),
    (complex(SQRT2, 0), "√2"),
)


def format_weight(value: complex, *, tolerance: float = 1e-9) -> str:
    """Plain-text weight, used by tests and non-HTML consumers."""
    for candidate, text in PRETTY_WEIGHTS:
        if abs(value - candidate) <= tolerance:
            return text
    if abs(value.imag) <= tolerance:
        return f"{value.real:.4g}"
    if abs(value.real) <= tolerance:
        return f"{value.imag:.4g}i"
    return f"{value.real:.3g}{value.imag:+.3g}i"


def html_weight(value: complex, *, style: str = "plain", tolerance: float = 1e-9) -> str:
    """Weight label for DOT.

    ``style="plain"`` (default) writes the bare radical ``√2``.
    ``style="ascii"`` falls back to ``sqrt(2)`` for setups where even the
    glyph is unavailable.
    """
    text = format_weight(value, tolerance=tolerance)
    if style == "ascii" and "√" in text:
        return text.replace("√", "sqrt(") + ")"
    return text


def to_dot(
    tdd: Tdd,
    *,
    rankdir: str = "TB",
    name: str = "TDD",
    font: str = DEFAULT_FONT,
    node_size: int = 17,
    edge_size: int = 15,
    sqrt_style: str = "plain",
    index_labels: dict[int, str] | None = None,
    weight_label: str = "label",
    splines: str = "spline",
    head_port: str | None = None,
    show_entry: bool = True,
) -> str:
    ids: dict[int, str] = {}
    nodes: list[tuple[str, int]] = []
    leaves: list[tuple[str, str]] = []
    edges: list[tuple[str, str, int, complex]] = []
    terminal_used = False

    def visit(node) -> str:
        nonlocal terminal_used
        if node is TERMINAL:
            terminal_used = True
            return "T"
        if isinstance(node, CvLeaf):
            if id(node) not in ids:
                name = f"L{len(leaves)}"
                ids[id(node)] = name
                leaves.append((name, node.label()))
            return ids[id(node)]
        assert isinstance(node, TddNode)
        if id(node) in ids:
            return ids[id(node)]
        node_name = f"n{len(ids)}"
        ids[id(node)] = node_name
        nodes.append((node_name, node.index))
        for bit, weight, child in (
            (0, node.low_weight, node.low),
            (1, node.high_weight, node.high),
        ):
            if weight == 0:
                continue
            edges.append((node_name, visit(child), bit, weight))
        return node_name

    root_name = visit(tdd.root)
    pairs = Counter((source, target) for source, target, _, _ in edges)

    lines = [
        f'digraph "{name}" {{',
        f'  graph [charset="utf-8", rankdir={rankdir}, splines={splines},'
        " nodesep=0.7, ranksep=1.0];",
        f'  node  [shape=circle, fixedsize=true, width=0.62, fontname="{font}",'
        f" fontsize={node_size}, penwidth=1.3];",
        f'  edge  [arrowhead=none, penwidth=1.3, fontname="{font}",'
        f" fontsize={edge_size}];",
        "",
    ]
    for node_name, index in nodes:
        custom = index_labels.get(index) if index_labels else None
        if custom is None:
            lines.append(f'  "{node_name}" [label=< <I>x</I><SUB>{index}</SUB> >];')
        else:
            lines.append(f'  "{node_name}" [label="{custom}"];')
    if terminal_used:
        lines.append('  "T" [label="1", style=filled, fillcolor="#eeeeee"];')
    for name, label in leaves:
        lines.append(
            f'  "{name}" [shape=box, style="rounded,filled", fillcolor="#f6f1e7", fixedsize=false,'
            f' label=<<FONT FACE="{font}" POINT-SIZE="{node_size}">{label}</FONT>>];'
        )
    lines.append("")

    # 默认不钉死入边端口（head_port=None），让 Graphviz 就近选择入口；
    # 传 head_port="auto" 才统一为 TB 的 n / LR 的 w。
    # 同一对节点的多条出边用斜向端口分开：TB sw/se，LR se/ne。
    if head_port == "auto":
        head_port = "n" if rankdir == "TB" else "w"
    tail_ports = ("sw", "se") if rankdir == "TB" else ("se", "ne")

    for source, target, bit, weight in edges:
        attributes = ["style=dotted" if bit == 0 else "style=solid"]
        if pairs[(source, target)] > 1:
            attributes.append(f"tailport={tail_ports[bit]}")
        if head_port is not None:
            attributes.append(f"headport={head_port}")
        label = html_weight(weight, style=sqrt_style)
        if label != "1":
            attributes.append(
                f'{weight_label}=<<FONT FACE="{font}" POINT-SIZE="{edge_size}">{label}</FONT>>'
            )
        lines.append(f'  "{source}" -> "{target}" [{", ".join(attributes)}];')

    if show_entry:
        lines.append("")
        lines.append('  "entry" [shape=point, width=0.01];')
        label = html_weight(tdd.weight, style=sqrt_style)
        attributes = []
        if label != "1":
            attributes.append(
                f'xlabel=<<FONT FACE="{font}" POINT-SIZE="{edge_size}">{label}</FONT>>'
            )
        suffix = f' [{", ".join(attributes)}]' if attributes else ""
        lines.append(f'  "entry" -> "{root_name}"{suffix};')
    lines.append("}")
    return "\n".join(lines) + "\n"
