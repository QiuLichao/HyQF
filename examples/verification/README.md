# HyQF 验证目标用例集

这组文件不是当前的回归测试，而是**验证器最终应该能判定**的目标用例：从简单到困难，每个文件是一对 `qfunc`（`left` / `right`），文件头注释写明目标结论、难度与依赖的数学事实。

## 目录

```
examples/verification/
  00_dv_identity.hyqf              L0  纯 DV 直线酉
  01_dv_rotation_add.hyqf          L0  旋转相加
  02_dv_conjugation.hyqf           L1  共轭
  03_dv_cx_reversal.hyqf           L1  两比特酉
  04_dv_deferred_measurement.hyqf  L1  测量 + 1 比特控制
  05_dv_bool_function.hyqf         L2  2 比特布尔函数
  06_cv_displacement_add.hyqf      L2  纯 CV：位移
  07_cv_rotation_add.hyqf          L2  纯 CV：旋转
  08_cv_squeeze_add.hyqf           L2  纯 CV：压缩
  09_cv_beam_splitter_add.hyqf     L3  两模式高斯
  10_hybrid_measure_vs_controlled.hyqf L4 混合：先测后控 vs 受控门后测
  11_hybrid_commuting_modes.hyqf   L4  混合：不同模式可交换
  12_hybrid_same_mode_compose.hyqf L4  混合：同模式载荷复合
  13_hybrid_teleport_cv_tail.hyqf  L5  隐形传态 + CV 尾巴
  14_hybrid_measure_order.hyqf     L5  测量顺序不同
  15_guard_not_equivalent.hyqf     L4  护栏：应当判不等价
  16_guard_non_gaussian.hyqf       L5  边界：应当判不知道
  17_hard_multi_measure_payload.hyqf L6 最难：3 测量 + Toffoli + 4 分支载荷
expected.json                      机器可读的期望结果
```

## 用例总表

| 文件 | 级别 | 目标结论 | 需要的验证能力 | 关键数学事实 |
|---|---|---|---|---|
| 00 | L0 | 等价 | 规则层 | `H·H = I` |
| 01 | L0 | 等价 | 规则层 | `RZ(a)RZ(b)=RZ(a+b)` |
| 02 | L1 | 等价 | 矩阵 / 共轭规则 | `X·RZ(θ)·X = RZ(−θ)` |
| 03 | L1 | 等价 | 两比特张量 | `(H⊗H)CX(H⊗H) = CXᵀ`（控靶互换） |
| 04 | L1 | 等价 | 测量 + 经典控制 | 测量与“以该 qubit 为控制”的门可交换 |
| 05 | L2 | 等价 | 两测量位 + 布尔函数 | Toffoli 的延迟测量版 |
| 06 | L2 | 等价 | CV 高斯 | `D(α)D(β)=D(α+β)`（α、β 共线时；否则多一个相位） |
| 07 | L2 | 等价 | CV 高斯 | `R(θ₁)R(θ₂)=R(θ₁+θ₂)` |
| 08 | L2 | 等价 | CV 高斯 | `S(ξ₁)S(ξ₂)=S(ξ₁+ξ₂)`（ξ₁、ξ₂ 共线时） |
| 09 | L3 | 等价 | 两模式高斯 | 固定 φ 时 `BS(θ₁)BS(θ₂)=BS(θ₁+θ₂)` |
| 10 | L4 | 等价 | 混合经典控制 | `CD` 不改控制位，测量可前移 |
| 11 | L4 | 等价 | 混合多模式 | 不同模式上的受控位移可交换 |
| 12 | L4 | 等价 | 混合载荷复合 | 同模式、参数共线时 `CD(α)CD(β)=CD(α+β)` |
| 13 | L5 | 等价 | 多测量 + 2 比特函数 + CV 载荷 | 隐形传态 + “受控 CV 门后测” |
| 14 | L5 | 等价 | 分支顺序归一化 | 不同 qubit 的测量可交换 |
| 15 | L4 | **不等价** | 反向判断 | `D` 与 `R` 不对易：`RDR† = D(αe^{iθ})` |
| 16 | L5 | **不知道** | 边界处理 | 三次相位 `V(γ₁)V(γ₂)=V(γ₁+γ₂)`，但非高斯 |
| 17 | L6 | 等价 | 综合 | 3 测量 + Toffoli + 4 分支 CV 载荷 |

## 等价性约定（必须先定死，否则结果无意义）

1. **语义**：对任意输入态，两个程序的输出（含经典结果的分布与量子态）相同。
2. **相位**：允许差一个**整体**全局相位 `e^{iφ}`；**分支之间的相对相位是物理的**，不允许逐分支另算。
3. **CV 范围**：只比较高斯映射 `(S, d)`；非高斯（如三次相位）→ `Unknown`。
4. **门语义**（与示例中的注释一致）：
   - `D(α) = exp(α a† − α* a)`
   - `R(θ) = exp(−iθ a†a)`
   - `S(ξ) = exp((ξ* a² − ξ a†²)/2)`
   - `BS(θ, φ)`：固定 `φ` 时构成单参数子群
   - `CD(α, q, m) = |0⟩⟨0|_q ⊗ I + |1⟩⟨1|_q ⊗ D(α)`
   - `CR(θ, q, m) = |0⟩⟨0|_q ⊗ I + |1⟩⟨1|_q ⊗ R(θ)`
5. **源声明门**：`CCX`、`SWAP`、`discard`、`V` 在示例里是源码声明的 qop；最终验证器必须把它们映射到**可信语义表**，否则只能报 `Unknown(no trusted semantics)`。

## 当前状态

- **00–03**：现有矩阵引擎已经能判 `equivalent`；
- **04–17**：现有验证器全部返回 `unknown`，原因分别是 `measurement`、`control`、`DV-only`、非高斯等——这些正是后续要补齐的能力。

也就是说：**这组用例同时充当“能力边界图”**，每完成一层能力，就有一批用例从 `unknown` 变成 `equivalent` / `not_equivalent`。

## 怎么用

未来接上 TDD + CV 载荷后，可以用一个简单的驱动器遍历 `expected.json`：

```python
import json
from pathlib import Path
from hyqf.verifier import check_equivalence

manifest = json.loads(Path("examples/verification/expected.json").read_text(encoding="utf-8"))
for case in manifest["cases"]:
    source = Path("examples/verification", case["file"]).read_text(encoding="utf-8")
    result = check_equivalence(source, case["left"], case["right"])
    assert result.verdict.value == case["expected"], (case["file"], result.verdict)
```

## 难度与预期的关系

- L0–L1：**必须**尽早通过（纯 DV，已有基础）；
- L2–L3：纯 CV 高斯，必须先建立 `(S, d)` 规范形；
- L4：混合，但控制可以归约成经典控制，是**第一个真正的里程碑**；
- L5：多测量、分支顺序、载荷依赖，考验比较算法（不能逐叶对齐）；
- L6：综合，且结构差异大，是“最终验收”级别的用例。
