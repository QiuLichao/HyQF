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
  verification/ 验证目标用例（18 个从易到难的成对程序）
  tdd_figures/  TDD 图（张量 → TDD → DOT → 图片）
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
| 测量、`if`、`new`、CV、源码 qop | ❌ 返回 `unknown` 并说明原因 |
| TDD 核心（张量 → 规范 TDD） | ✅ 最小实现，用于出图 |
| TDD 收缩、等价判定 | ⬜ 待实现 |

验证结论为 `equivalent / not_equivalent / unknown` 三值；`unknown` 必须带原因。
`examples/verification/README.md` 给出每一层能力对应的目标用例。
