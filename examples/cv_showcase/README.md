# CV 展示：程序与 TDD 一一对应

每个用例一个文件夹，程序和它的 TDD 放在一起：

```text
cases/01_cv_displacement/
    left.hyqf      左边程序
    left.png       左边程序的收缩 TDD
    right.hyqf     右边程序
    right.png      右边程序的收缩 TDD
    verdict.txt    判定、方法、形状比较
```

重新生成（会覆盖 `*.dot`、`*.png`、`verdict.txt`）：

```powershell
python examples/cv_showcase/demo.py
```

## 用例

| # | 文件夹 | 内容 | 判定 | 形状 |
|---|---|---|---|---|
| 01 | `01_cv_displacement` | 单模位移：`D(1j)` vs `D(0.5j)·D(0.5j)` | equivalent | 相同 |
| 02 | `02_cv_displacement_sum` | `D(1j)·D(2j)` vs `D(3j)` | equivalent | 相同 |
| 03 | `03_cv_rotation` | 两段 `R` vs 一段 `R` | equivalent | 相同 |
| 04 | `04_cv_squeeze` | 两段 `S` vs 一段 `S` | equivalent | 相同 |
| 05 | `05_cv_beamsplitter` | 两段 `BS` vs 一段 `BS` | equivalent | 相同 |
| 06 | `06_cv_conditional` | 测量控制的 `D(1j)` vs 分支内两次 `D(0.5j)` | equivalent | 相同 |
| 07 | `07_cv_else` | `if/else` vs 两个互补 `if` | equivalent | 相同 |
| 08 | `08_cv_order_guard` | `D;R` vs `R;D`（顺序守卫） | **not_equivalent** | 不同 |
| 09 | `09_cv_dv_mix` | `CX`、测量、条件位移 | equivalent | 相同 |
| 10 | `10_scope_cd` | `CD`（qubit 控制的 CV） | **unknown** | 无 TDD |
| 11 | `11_cv_in_middle` | CV 在程序中间 vs 在末尾 | equivalent | 相同 |

## 序列会先合并再挂叶子

叶子上的 CV 序列在创建时自动化简（`CvSequence.simplify()`）：

- `D(a)·D(b) → D(a+b)`
- `R(t1)·R(t2) → R(t1+t2)`
- `S(x1)·S(x2) → S(x1+x2)`（参数共线时）
- `BS(t1,φ)·BS(t2,φ) → BS(t1+t2,φ)`
- 参数为 0 的恒等门直接去掉

所以 `D(1j)·D(2j)` 的叶子显示为 `D(3j)`，和右边完全一致——这就是 01–07、09、11 形状相同的原因。

## 怎么看 TDD

- 圆形节点：DV / 结果位索引（`in0`、`out1`、`c`）；
- 虚线 / 实线：0-分支 / 1-分支；
- 圆角方框：CV 叶节点（`D(1j; m0)`、`R(0.5; m0)` 等），纯 DV 叶子是 `1`；
- 不同 CV 序列是不同叶子，不合并；判等时把序列复合为 `(S,d)` 比较。

## 结论

- **合并之后，等价程序的 TDD 形状也一致**（01–07、09、11）；
- 08 的顺序差异无法通过合并消除，叶子序列不同，判为不等价；
- 10 展示范围边界：`CD` 返回 `unknown`，并给出原因。
