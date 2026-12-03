# 展示材料：两个验证示例

给 5–8 分钟小展示准备的材料。每个示例都按同一条线走：

```text
源码  →  量子电路  →  建立 TDD（门/测量的张量）  →  收缩后的 TDD  →  结论
```

## 文件

| 路径 | 内容 |
|---|---|
| `showcase.py` | 生成全部图（电路图 + TDD 图） |
| `figures/*.png` | 电路图与 TDD 图（另有同名 `.dot` 和 `.svg`） |
| `latex/*.tex` | 四个电路的 quantikz 源码（可选，自己编译更精致） |

重新生成：

```powershell
python showcase/showcase.py
python tools/render_dot.py showcase/figures
```

## 示例一：纯酉电路（`examples/verification/03_dv_cx_reversal.hyqf`）

```hyqf
// left
qfunc left(a: Qubit, b: Qubit) -> (Qubit, Qubit) {
    let a = H(a);
    let b = H(b);
    let (a, b) = CX(a, b);
    let a = H(a);
    let b = H(b);
    return (a, b);
}
// right: CX(b, a)
```

| 展示物 | 文件 |
|---|---|
| 左电路 | `figures/unitary_left.png` |
| 右电路 | `figures/unitary_right.png` |
| 建立的 TDD（CX 门张量） | `figures/unitary_gate_tdd.png` |
| 收缩后的 TDD（整个电路） | `figures/unitary_final_tdd.png` |

数字：

```text
门序列      H(a) H(b) CX(a,b) H(a) H(b)
门张量      5 个：(0,2) (1,3) (2,3,4,5) (4,6) (5,7)
CX 的 TDD   9 个节点
收缩后      labels=(0,1,6,7)，9 个节点（in0, in1, out0, out1）
结论        equivalent（method=matrix）
```

## 示例二：测量 + 分支（`examples/verification/04_dv_deferred_measurement.hyqf`）

```hyqf
// left：先测 q，再用结果控制 X(t)
qfunc left(q: Qubit, t: Qubit) -> (Qubit, Qubit) {
    let (q, c) = measure_z(q);
    if (bool(c)) {
        let t = X(t);
    }
    return (q, t);
}
// right：先 CX(q,t)，再测 q
```

| 展示物 | 文件 |
|---|---|
| 左电路 | `figures/measurement_left.png` |
| 右电路 | `figures/measurement_right.png` |
| 建立的 TDD（测量 COPY 张量 δ_{c,x,y}） | `figures/measurement_tensor_tdd.png` |
| 收缩后的 TDD（保留结果位 c） | `figures/measurement_final_tdd.png` |

数字：

```text
测量张量    δ_{c,x,y}，5 个节点（标签 x, y, c）
分支        先收缩成算子 F，再拼 |0⟩⟨0|⊗F₀ + |1⟩⟨1|⊗F₁
收缩后      labels=(0,1,2,3,5)，15 个节点（in0, in1, out0, c, out1）
结论        equivalent（method=tdd-ensemble，逐结果比较）
```

## 讲解顺序（建议）

1. **源码**：左右两个函数，签名相同。
2. **电路图**：对着图复述每个门/测量。
3. **建立的 TDD**：
   - 门 = 张量，线 = 共享索引；
   - 测量 = rank-3 COPY 张量，结果位 `c` 是经典标签；
   - `if` 分支 = 子网络先收缩成算子 `F`，再拼 `|0⟩⟨0|⊗F₀ + |1⟩⟨1|⊗F₁`。
4. **收缩后的 TDD**：
   - 共享索引逐条求和（`mul` + `sum_out`）；
   - 结果位 `c` 不求和，保留为开放索引（ensemble）；
   - TDD 是规范形（哈希共识 + 权重规范化），所以结构相等 = 张量相等。
5. **结论**：
   - 03 用矩阵引擎（忽略全局相位、容差 1e-8）；
   - 04 用动态引擎（逐结果比较、容差 1e-9）。

## 一句话记忆

> 门是张量，线是共享索引，测量是 COPY，`if` 是"分支算子 + 结果位投影"；
> 收缩就是沿共享索引求和，剩下的 TDD 就是电路的算子表示。

## LaTeX

`latex/` 下四个文件用 [quantikz](https://ctan.org/pkg/quantikz)：

```powershell
pdflatex showcase/latex/unitary_left.tex
```

`measurement_left.tex` 用 `\cwbend{1}` 画经典控制线；如果你的 quantikz 版本不支持，删掉该命令即可（文件里有注释说明）。

## 当前限制（被问到时可以说明）

- 分支体内不能再嵌套 `if`、不能测量/丢弃；
- 条件只支持单比特 `bool(c)` / `!bool(c)`；
- 动态比较的复杂度是 `2^(结果数+量子位数)`，适合小例子；
- 矩阵引擎上限 6 比特，数值判定不是形式证明。


## 附加：带 CV 的 TDD

`figures/cv_conditional_tdd.png` 是下面这个程序收缩后的 TDD：

```hyqf
qfunc left(q: Qubit, m: Qumode) -> (Qubit, Qumode) {
    let q = H(q);
    let (q, c) = measure_z(q);
    if (bool(c)) { let m = D(1.0j, m); }
    return (q, m);
}
```

叶节点不再是唯一的 `1`：一条路径落在 `1`（不位移），另一条落在方框 `D(1j; m0)`（位移）。叶节点按 CV 序列区分，不合并。
