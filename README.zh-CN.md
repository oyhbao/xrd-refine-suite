# xrdrefine

**FullProf + Jade + Origin 三软件联合的可还原"指挥层"。**

实验室 XRD 精修本质上是三个软件之间的接力：**Jade** 找相，**FullProf** 做
Rietveld，**Origin** 出图。物理计算本来就在软件里——缺的是一条受控、可审计的
交接路径。

`xrdrefine` 只做这条路径，并遵守三条硬规则：

1. **原始数据绝不被修改。** 每个文件登记 SHA-256、只读副本进场、结束时重新
   哈希。任何会改动原始文件的流程直接抛错，而不是"悄悄成功"。
2. **精修由软件完成，不由本包代劳。** Rietveld 由 FullProf 执行；本包只负责
   准备控制文件、调用 `fp2k.exe`、解析 `.sum`。Python 里的拟合模块是独立
   **交叉核对**，明确标注，不冒充精修引擎。
3. **每次运行可还原，插件可持续更新。** 联合清单记录输入、参数、引擎版本与
   输出哈希；版本检查与更新路径让插件能一直跟进。

---

## 联合流程

```
原始谱（只读，登记 SHA-256）
        │  vault.register + vault.stage  →  只读副本
        ▼
[1] Jade        生成 Jade 可直接打开的两列文件；操作者做
                扣背景 / 寻峰 / Search-Match；导出峰表
        │  engines.jade
        ▼
[2] FullProf    载入已有可用 .pcr，按需在副本上做列位精确修改，
                运行 fp2k.exe，解析 .sum/.prf
        │  engines.fullprof
        ▼
[3] Origin      通过 COM 在 Origin 里生成 实测/计算/差值 图，
                或导出可导入的 ASCII + LabTalk 脚本
        │  engines.origin
        ▼
vault.verify  →  原始文件字节不变；写出 joint_manifest.json
```

一次调用跑完整条链：

```python
from xrdrefine import run_joint_workflow

result = run_joint_workflow(
    r"D:\xrd\BFO-H1\BFO_H1.dat.dat",
    r"D:\work\BFO-H1",
    template_pcr=r"D:\xrd\BFO-H1\BFO_H1.pcr",
    origin_image=r"D:\work\BFO-H1\rietveld.png",
    run_origin=True,
)
print(result.unchanged)                 # True = 原始文件未被改动
print(result.fullprof["result"]["rwp"]) # 来自 FullProf 自己的 .sum
```

命令行：

```bash
xrdrefine joint BFO_H1.dat.dat work/ --template BFO_H1.pcr --origin --origin-image work/fig.png
xrdrefine update
```

---

### 图配色

配色对齐目标期刊的 Rietveld 图：**实测=黑色空心圆、计算=红线、差值=蓝线、
布拉格刻度=黄色（第一相）/绿色（第二相）**。配色定义在 `xrdrefine.themes`，
Origin 自动化与 matplotlib 备用图共用同一套：

```python
from xrdrefine.engines import origin
origin.plot_rietveld(
    prf.two_theta, prf.y_obs, prf.y_calc, difference=prf.y_diff,
    bragg_positions={"Pm-3m": pos_a, "R3c": pos_b},   # 逐相配色
    theme="paper-small-2025",
    out_image="rietveld.png", out_project="rietveld.opju",
)
```

---

### 多相精修

两相控制文件和单相完全不是一回事：每相要有自己的标度、晶胞与布拉格刻度，
而**重复的精修码会被 FullProf 当成约束**，把两个参数绑在一起。`sanitise_multi_phase`
给每相独立的码段，并把失控的择优取向复位：

```python
from xrdrefine.multiphase import sanitise_multi_phase

res = run_joint_workflow(
    "BFO_H1.dat.dat", "work/two-phase",
    template_pcr="BFO_H1 - pbnm.pcr",
    edit_control=lambda doc: sanitise_multi_phase(doc, ncy=20),
    origin_image="rietveld.png", origin_project="rietveld.opju",
    run_origin=True,
)
for phase in res.results["phases"]:
    print(phase["name"], phase["fraction_percent"], phase["cell"]["a"], phase["bragg_r"])
```

结果逐相给出：相含量、晶胞 ± e.s.d.、原子、Bragg R、反射数。`fraction_check`
校验相含量之和为 100%，`rwp_gain` 量化"加第二相到底值不值"。

两相 BiFeO3 实测（R3c + Pbnm），**把次要相晶胞固定到文献值**（ICSD 162895）而不是放它乱跑：

| 相 | 相含量 | a (Å) | c (Å) | Bragg R | 反射数 |
|---|---:|---:|---:|---:|---:|
| R3c | 83.2 % | 5.65585 | 13.80735 | 31.3 | 30 |
| Pbnm | 16.9 % | 5.61328（固定） | 7.97114（固定） | 66.2 | 91 |

Rwp = 28.7%，GoF = 3.96，原始文件未变。单相 R3c 的 Rwp = 30.6%，所以第二相
把拟合改善了 **6.2%**——统计上被支持，但 R_Bragg = 66% 说明它**结构上没被定好**。
能写进论文的句子是"存在少量 Pbnm 第二相并改善拟合"，**不是**"Pbnm 相含量 16.9%"。
若让 Pbnm 晶胞自由跑，会得到 16% 且 Bragg R≈95%，那更糟；代码两种结果都给，
并用 `rwp_gain` / `fraction_check` 把判断显式化。

专业配方（已实现于 `xrdrefine.multiphase`）：

1. `sanitise_multi_phase`：每相独立标度/晶胞码，复位择优取向；
2. `constrain_phase_cell`：把次要相固定到文献晶胞；
3. 先精修标度 + 主相晶胞，再放原子；
4. Bragg R 不过关时只报"上限"，不报硬相含量。

---

## 一次运行产出什么

```
run_dir/
├── project/                    # FullProf 工程四件套
│   ├── sample.pcr   sample.cif   sample.sum   sample.hkl
│   └── sample.dat   sample.prf   sample.out   project_manifest.json
├── multicolumns.txt            # 2θ、Yobs、Ycalc、Yobs−Ycalc、背底 + 布拉格位置
├── results.json  results.csv   # R 因子、晶胞 ± e.s.d.、原子、相含量、Bragg R
├── rietveld.opju               # Origin 工程（含 Rietveld 图）
├── rietveld.png                # 渲染出的图
├── jade_checklist.md           # 仅在需要 Jade 补强时生成
└── joint_manifest.json         # 哈希、参数、数据保全证明
```

`multicolumns.txt` 就是 WinPLOTR 那一步产出的表：2θ、实测、计算、实测−计算、
背底，以及来自 `.hkl` 的布拉格位置（2θ、d、h、k、l、多重度）。Origin 图正是
用这张表画出来的。

### Jade 补强（FullProf 搞不定时）

永远先跑 FullProf。若 Rwp 超过闸门、GoF 远离 1，或 FullProf 报硬错误，流程会
写出 `jade_checklist.md` 与 `jade_input.txt`，并**明确标注当前结果未达发表标准**。
补强路径就是实验室实际做法：

1. Jade：扣背景、寻峰、峰形拟合、看残差；
2. Jade：`File -> Save -> Primary pattern as *.txt`（干净的 2θ/强度两列）；
3. 把这份干净 txt 交回，重跑 FullProf。

---

## 三个引擎的真实分工

| 软件 | 接口 | 本包做什么 | 本包**不**做什么 |
|---|---|---|---|
| **FullProf** | `fp2k.exe` 控制台 | 准备 `.pcr`/`.dat`、列位修改、运行、解析 `.sum`/`.prf` | 重算 Rwp、晶胞或结构因子 |
| **Jade** | 仅 GUI（本机未注册任何 COM） | 生成 Jade 可读输入、为操作者启动、读取导出峰表、内置操作步骤 | 假装驱动 GUI，或复刻其专有算法 |
| **Origin** | COM（`originpro`） | 建工作表、画实测/计算/差值图、保存图与工程 | 没装 Origin 时伪造图 |

本机实测：Jade 6.5 **没有**注册 `Jade.*` ProgID 或 TypeLib，因此"文件桥 +
明确步骤"才是诚实的集成方式；Origin 2024 有 COM，装了 `originpro` 就能自动化。

---

## 数据保全契约

```python
from xrdrefine.vault import DataVault

vault = DataVault("work")
record = vault.register("BFO_H1.dat.dat")
staged = vault.stage(record)          # 只读副本，哈希已校验
# ……所有计算都在 staged 上……
vault.assert_untouched()              # 原始文件变了就抛错
```

`vault.guard(path)` 会拒绝返回指向已登记原始文件的路径，误写会立刻失败。
联合清单里带前后哈希与 `unchanged` 标志。

---

## 科学自检

* 52 项自动化测试（`python -m pytest tests -q`）。
* 每个空间群做**群闭包**与 Wyckoff 多重度校验。
* 每个元素的 X 射线散射因子校验 `f0(0)=Z`。
* 用 FullProf 自带的 **LaB6 实验室 X 射线算例**跑联合流程：软件给出
  Rwp ≈ 21.4%，事后哈希证明源文件字节不变。
* 线宽交叉核对用合成真值验证；适用边界写在 `reports/selfcheck.md`，不藏。

---

## 持续更新

```bash
xrdrefine update            # 对比已安装版本与最新 tag
xrdrefine update --apply    # 执行文档化的更新命令
```

```python
from xrdrefine.update import check, plan_update
print(check().to_dict())
print(plan_update())
```

插件就是普通 Python 包：在检出目录 `pip install -e .`，或
`pip install --upgrade git+https://github.com/oyhbao/xrd-refine-suite.git`。
语义化版本 + CHANGELOG + 每次推送跑 CI，升级可预期。

---

## 安装

```bash
git clone https://github.com/oyhbao/xrd-refine-suite.git
cd xrd-refine-suite
python -m pip install -e ".[dev]"
```

FullProf 是外部软件：设 `FULLPROF_EXE`，或让它自动找
`C:\FullProf_Suite\fp2k.exe`。Origin 自动化需要 `pip install originpro` 且有授权。

## Agent 技能

`skill/xrd-refinement/SKILL.md` 让 DeepSeek Harness 在遇到精修任务时自动按本流程
执行。安装：

```bash
cp -r skill/xrd-refinement ~/.dsh/skills/
```

## 引用与许可

引用见 [`CITATION.cff`](CITATION.cff)；FullProf 需单独引用
（Rodríguez-Carvajal, *Physica B* **192**, 55, 1993）。MIT 许可。
