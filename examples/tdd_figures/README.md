# TDD 图

把 TDD（张量决策图）画成论文风格的图。

## 目录

```
examples/tdd_figures/
  render.py          张量 → 规范 TDD → Graphviz DOT（主流程）
  contract_demo.py   HyQF 电路 → 张量网络 → 逐步 TDD 收缩 → DOT
  draw_tdd.py        matplotlib 备选画法（无 Graphviz 时用）
  figures/           生成物：*.dot 与 *.png / *.svg
```

## 收缩演示（HyQF → TDD）

```powershell
python examples/tdd_figures/contract_demo.py
python tools/render_dot.py examples/tdd_figures/figures/contraction
```

它把 `H; CX; RZ` 这个 2 比特电路转成张量网络：

```text
T0: labels=(0,2)          H 门
T1: labels=(1,2,3,4)      CX 门
T2: labels=(4,5)          RZ 门

步骤 1: (0,2) ⊗ (1,2,3,4) 沿 [2] 收缩  → (0,1,3,4)
步骤 2: (4,5) ⊗ (0,1,3,4) 沿 [4] 收缩  → (0,1,3,5)
```

每一步都会写一张 `stepN.dot`，最终结果写 `final.dot`（索引名换成 `in0/in1/out0/out1`），并与矩阵引擎逐项对比。

## 数据流

```
张量（dict: 赋值 → 复数）
   │  hyqf.verifier.tdd.build_tensor     规范 TDD：切片、提公因子、消冗余、哈希共识
   ▼
TDD
   │  hyqf.verifier.tdd_dot.to_dot       DOT：虚线/实线、权重、零边、去重
   ▼
figures/*.dot
   │  tools/render_dot.py                自动找 dot，批量渲染
   ▼
figures/*.png / *.svg
```

## 一键生成

```powershell
# 1) 生成 DOT（竖版；加 --lr 额外生成横版）
python examples/tdd_figures/render.py

# 2) 渲染成图片（Graphviz 不在 PATH 也能用，工具会自动找）
python tools/render_dot.py examples/tdd_figures/figures

# 想换格式/分辨率
python tools/render_dot.py examples/tdd_figures/figures -f png,svg,pdf -d 300
```

`render_dot.py` 会跳过未变化的文件；`--force` 强制重渲染，`--where` 只打印找到的 `dot` 路径。

## 三个示例

| 图 | 张量 | 节点数 | 含义 |
|---|---|---|---|
| `h_gate` | `1/sqrt(2) · [[1,1],[1,-1]]` | 2 | H 门 |
| `identity` | `[[1,0],[0,1]]` | 3 | 恒等（`H;H` 的收缩结果） |
| `measurement_copy` | `δ_{c,x,y}` | 5 | 测量 COPY 张量 |

## 绘图约定

- 圆点 = 节点，里面写索引（斜体 + 下标）；terminal 是灰底圆点，写 `1`；
- **虚线 = 0-successor（low）**，**实线 = 1-successor（high）**；
- 权重只标非 1 的边，并且用**边标签**（`label`）而不是浮动标签：边会绕开标签，权重和边不会错位；代价是边由 `splines=spline` 轻微弯曲。想要直角直线可传 `to_dot(..., splines="polyline")`（此时标签会贴在边旁）；
- 权重为 0 的分支不画（缺失路径即取值 0）；
- 共享子图只画一份（TDD 是 DAG）；
- 全局权重画成根上方的入口点；
- **根节点总有入边**：从 `entry` 点画一条箭头进入根；全局权重不是 1 时把权重标在这条边上（`show_entry=True`，默认；传 `False` 可去掉）。
- **入边端口默认不固定**（`head_port=None`）：Graphviz 就近选入口，交叉最少。传 `head_port="auto"` 会统一成竖版顶部 / 横版左侧，入口整齐但入口附近容易交叉。两种效果见 `figures/headport_compare/`。
- 同一对节点之间的多条出边用斜向端口分开：竖版 `sw`/`se`、横版 `se`/`ne`，间距约为节点直径的 0.71 倍（`w`/`e` 是 1 倍，太宽）。

## 渲染参数

| 参数 | 默认 | 说明 |
|---|---|---|
| `rankdir` | `TB` | 竖版、链式 TDD 无交叉；`LR` 更宽但长边会穿过中间节点 |
| `splines` | `polyline` | 直线段；`curved` 会出现诡异弧线 |
| `font` | `Cambria` | 本机能加载的学术衬线；`Times New Roman` 会被 Pango 回退成 Sans |
| 权重格式 | `√2` | 裸根号字形，不加横线；`sqrt_style="ascii"` 可退回 `sqrt(2)` |

## 常见问题

| 现象 | 原因 / 解决 |
|---|---|
| `dot: 无法将“dot”项识别…` | 用 `python tools/render_dot.py ...` 自动找，或 `--dot <路径>` |
| `syntax error ... near 'digraph'` | `.dot` 带了 UTF-8 BOM；用 Python 的 `write_text(encoding="utf-8")` 写文件 |
| 字体回退警告 | 换 `font="Cambria"`（或 Palatino/Georgia），别用 Times New Roman |
| 横版出现交叉 | 长边跨层导致；改回 `TB`，或用手写坐标 + `neato -n2` |
