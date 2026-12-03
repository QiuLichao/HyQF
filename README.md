# HyQF

混合 CV-DV 量子编程语言的编译器前端与等价性验证原型。

## 目录

```
hyqf/
  frontend/     词法、语法、AST、打印
  semantics/    类型、效果、qop 注册表、线性所有权、语义模型
  symbolic/     局部重写规则与正规化
  verifier/     等价判定（规则 → 矩阵）、TDD 与 DOT 导出
diagnostics/    统一诊断
tests/          pytest（fixtures 驱动）
examples/
  verification/ 19 个验证目标用例
  tdd_figures/  TDD 图（张量 → TDD → DOT → 图片）
  cv_showcase/  CV 展示（源码 → 判定 → TDD）
showcase/        汇报用示例（源码 → 电路 → TDD → 收缩）
tools/
  render_dot.py DOT 批量渲染（自动定位 Graphviz）
HYQF_DESIGN.md              语言设计
FHQIR_*.md                  IR、文本格式、schema、化简规则
```

## 快速开始

```powershell
# 测试
python -m pytest -q

# 前端演示：解析 + 类型/效果
python demo.py

# 等价性验证演示
python verify_demo.py

# TDD 图：生成 DOT 并渲染
python examples/tdd_figures/render.py
python tools/render_dot.py examples/tdd_figures/figures
```

## 验证能力现状

| 能力 | 状态 |
|---|---|
| 直线酉电路（H / X / RZ / CX） | ✅ 规则层 + 矩阵层 |
| 测量 + 布尔表达式条件（`&&`/`||`/`!`/`==`/`!=`）+ `else` + 分支内嵌套 `if`/测量/`discard` | ✅ 动态引擎（TDD 张量网络，逐结果比较） |
| 高斯 CV（`D`/`R`/`S`/`BS`）：符号序列挂到 TDD 叶节点，叶节点按序列区分、不合并 | ✅ 动态引擎（叶权重 `(S,d)` 复合比较） |
| `CD`/`CR`/`JC`、`measure_x`/`measure_n`、非高斯 | ❌ 返回 `unknown` 并说明原因 |
| TDD 核心（张量 → 规范 TDD） | ✅ 哈希共识 + 权重规范化 |
| TDD 收缩、等价判定 | ✅ 收缩 + 逐结果/擦除比较（规模受限） |

测量按 Hong et al. 2021 编码：测量是 rank-2 / rank-3 COPY 张量，
经典受控门是 rank-3 张量（`c = 0` 单位、`c = 1` 门），
结果位保持开放，对每个结果分支比较剩余算子。

验证结论为 `equivalent / not_equivalent / unknown` 三值；`unknown` 必须带原因。
`examples/verification/README.md` 给出每一层能力对应的目标用例。
