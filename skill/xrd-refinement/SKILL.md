---
name: xrd-refinement
description: >
  XRD 精修（Rietveld / 峰形拟合 / 晶胞精修 / 晶粒尺寸与应变 / 多相定量）的强制工作流。
  凡是用户提到「精修」「Rietveld」「XRD 拟合」「FullProf」「Jade」「Origin 出图」
  「晶胞参数」「晶粒尺寸」「应变」「两相定量」「峰形」「Rwp」「CIF 精修」，或给出一份
  XRD 谱/`.pcr`/`.sum`/`.prf` 并要求得到可发表数据时，必须先加载本技能，并用 xrdrefine
  工具链产出可还原结果，而不是凭记忆报数或手工拼凑。
whenToUse: >
  任何 XRD 精修、峰形拟合、晶胞/尺寸/应变分析、FullProf 控制文件与结果处理、
  Jade 等价计算、Origin 出版图导出、以及"这个数怎么来的/能不能复现"的追问。
  用户说"精修一下""做个 Rietveld""算晶胞""算晶粒尺寸""出个精修图"时触发。
---

# XRD 精修（xrd-refinement）

本技能把「Jade → FullProf → Origin」这条手工链变成可复现、带不确定度、
能写进论文的流程。**核心原则：任何进入论文的数字，都必须能由一条命令重新算出来。**

---

## 0. 铁律（不得违反）

1. **先加载技能再动手**：遇到精修任务，先读本文件，用 `xrdrefine`，不要凭经验手算。
2. **报数必须带不确定度**：晶胞给 e.s.d.，峰位/半高宽给拟合标准误，Rwp 给 Rp/Rexp/χ²。
3. **区分适用区间**：线宽分析（Scherrer / Williamson-Hall）只适用于「峰可分辨、D < ~1 μm」；
   超出区间必须走 Rietveld。不许把失效区间的结果包装成结论。
4. **不伪造、不外推**：没有的数据不写，拟合不收敛就如实报告并回退。
5. **可还原**：每次正式分析都生成 `manifest.json`；论文级结果附复现脚本。
6. **真值优先**：能从原始文件重算的，不用手抄的中间值。

---

## 1. 本机环境（已确认）

| 组件 | 路径 / 版本 |
|---|---|
| 工具包仓库 | `D:\deepseek harness\deepharness\xrd-refine-suite` |
| Python 包 | `xrdrefine`（已 editable 安装，任意目录可 `import`） |
| FullProf | `C:\FullProf_Suite\fp2k.exe`（7.30, Mar2020） |
| Jade | `D:\MDI Jade 6`（6.5；Plus 模块未授权，无 WPF/晶胞精修/Easy Quant） |
| Origin | `C:\Program Files\OriginLab\Origin2024\Origin64.exe` |
| Python | 3.13（numpy/scipy/matplotlib 已装） |

若换机器：`pip install -e "<repo>"`，或设 `FULLPROF_EXE` 指向 `fp2k.exe`。

---

## 2. 标准流程（按顺序，不要跳步）

### 2.1 读数据

```python
from xrdrefine import load_pattern
pattern = load_pattern(path)          # .xy/.txt/.csv/.dat/.xrdml/.ras
```

- `.dat` 若是 FullProf 原生格式，首行是 `2θmin 2θmax`；`header="auto"` 已做保守判定。
- Bruker `.raw/.brml` 不支持原生解析：让用户导出文本或 `.xrdml`，不要硬解。
- 先看 `pattern.two_theta_range`、`step`、`noise_level()`；异常先停下问清楚。

### 2.2 扣背景 + 可选剥 Kα2

```python
from xrdrefine.preprocess import remove_background
corrected, bg = remove_background(pattern, method="snip", iterations=80)
```

- 有非晶鼓包（常见 10–25°）用 SNIP，窗口 60–120；多项式阶数 6–8 仅作对照。
- **判据**：鼓包应基本消失，主峰两侧基线接近 0。
- 需要剥 Kα2 时用 `strip_ka2`，剥完再拟合。

### 2.3 寻峰 + 赝 Voigt 拟合

```python
from xrdrefine import peaks
idx  = peaks.find_peaks(corrected, prominence_sigma=6, height_sigma=4)
fits = peaks.select_reliable_peaks(peaks.fit_all_peaks(corrected, idx))
```

- `select_reliable_peaks` 会丢弃 r²<0.8 的拟合，并按 1.5×FWHM 合并重复检测。
- **判据**：每个峰 r² > 0.9；相邻峰中心距 ≥ 1.5×FWHM；峰位与 PDF 卡偏差 < 0.05°。

### 2.4 尺寸 / 应变（必须先扣仪器展宽）

```python
from xrdrefine.workflow import analyze_pattern
report = analyze_pattern(
    pattern, background="snip", snip_iterations=80,
    instrument_u=0.008, instrument_v=-0.004, instrument_w=0.006,   # 来自 LaB6/Si 标样
)
wh = report.williamson_hall
```

- **没有标样 U/V/W 就不要报绝对尺寸**，只能报相对趋势，或转 Rietveld。
- **判据**：W-H 的 R² > 0.8；截距为正；尺寸与 TEM/谢乐数量级一致。
- 失效区间：D > ~1 μm、强重叠峰、未剥 Kα2 → 直接 Rietveld。

### 2.5 Rietveld（FullProf）

**推荐从已有 `.pcr` 出发**（最稳），工具包负责运行与解析：

```python
from xrdrefine.rietveld import FullProfRunner
run = FullProfRunner().run("sample.pcr", workdir=".")
print(run.result.rwp, run.result.cells, run.result.atoms)
```

从结构新建 `.pcr` 用 `xrdrefine.rietveld.pcr.write_pcr`，但必须：

- 空间群符号用 FullProf 自己的写法：`R 3 c`、`F m -3 m`、`P b n m`（不要写 `R-3c`）；
- `.dat` 用 `write_dat`（固定列宽），否则大数值会被 FullProf 截断；
- 首次跑完先看 `run.stdout` 是否 `Normal end`，再谈 Rwp。

**参数释放顺序（每步跑一次，Rwp 变差就回退）**：

1. 标度因子
2. 零位 + 背景
3. 晶胞
4. 峰形 U、V、W
5. 不对称
6. 原子坐标 / 占位
7. 温度因子

**质量闸门（论文级）**：

- Rwp < 15%（实验室数据、峰形良好）；GoF 接近 1；
- 差值曲线无系统性起伏；
- 晶胞 e.s.d. 非 0；占位率 0–1；Biso > 0；
- 空间群、设置、起始结构来源（ICSD/COD/PDF）写清楚。

### 2.6 出图（出版级）

```python
from xrdrefine.plotting import plot_rietveld, save_figure
import matplotlib.pyplot as plt
plot_rietveld(x, yobs, ycalc, difference=yobs-ycalc,
              bragg_positions=positions, rwp=rwp)
save_figure(plt.gcf(), "figure.png", dpi=600)
```

- 惯例：黑空心圆=实测，红线=计算，蓝线=差值（独立偏移轴），竖线=布拉格位置。
- Origin 用户：`export.write_rietveld_for_origin(...)` + `origin_labtalk_script(...)`。

### 2.7 可还原

```python
from xrdrefine.provenance import Manifest
m = Manifest(kind="rietveld", parameters={...})
m.add_input(raw_path); m.add_output("figure.png"); m.write("manifest.json")
m.reproduce_script(".")
```

---

## 3. 常见故障速查

| 现象 | 根因 | 处理 |
|---|---|---|
| `FindFMT: separator missing` | `.pcr` 字段列宽不对 | 用 `write_pcr` 生成，或从已知可用 `.pcr` 起手 |
| `NO REFLECTIONS FOUND` | 空间群写法错 / 晶胞与 2θ 范围不匹配 | 改 `R 3 c` 这类写法；核对 Thmin/Thmax |
| Yobs 比原始小 100 倍 | `.dat` 变宽/制表符导致定宽误读 | 用 `write_dat`（固定列宽） |
| Rwp 卡在 30% 以上 | 低角非晶鼓包未被背景模型吃掉 | 增大 SNIP 窗口；或单独拟合鼓包；或提高背景阶数 |
| W-H R² 低 | 峰重叠 / 仪器展宽未扣 / Kα2 未剥 | 按 2.4 的判据逐项排查，必要时转 Rietveld |
| 晶胞 e.s.d.=0 | 参数未真正释放 / 码位为 0 | 检查 `.pcr` 的 Code 列 |

---

## 4. 交付物清单（缺一不可）

1. 原始文件（不改动）+ `manifest.json`；
2. 分析脚本（能一条命令重跑）；
3. 结果表：Rwp/Rp/Rexp/χ²、晶胞 ± e.s.d.、尺寸/应变 ± e.s.d.；
4. 出版图（实测/计算/差值 + 布拉格刻度）；
5. 一段"这些数字怎么来的"文字说明（对应 `docs/workflow-jade-fullprof-origin.md`）。

---

## 5. 与 Jade / Origin 的边界

- **Jade**：只用于物相检索与人工核对；不要把 Jade GUI 里的数字当唯一来源。
  本机 Jade Plus 模块未授权，晶胞精修/Easy Quant 本来就用不了。
- **Origin**：只负责最终版式；数据从 `export` 导出，保证图与数一致。
- **FullProf**：Rietveld 的物理计算仍由它完成；本技能负责输入生成、执行、
  结果解析与质量闸门，不替代其物理内核。

---

## 6. 参考

- 仓库：https://github.com/oyhbao/xrd-refine-suite
- 工作流：`docs/workflow-jade-fullprof-origin.md`
- 中文 SOP：`docs/sop-zh.md`
- 发表检查表：`docs/publication-checklist.md`
- 可还原模型：`docs/reproducibility.md`
- 自检报告：`reports/selfcheck.md`
