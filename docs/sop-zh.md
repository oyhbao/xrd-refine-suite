# XRD 精修标准操作流程（SOP）

面向实验室日常：从仪器导出的原始谱，到可写进论文的 Rwp、晶胞参数与
晶粒尺寸/应变。每一步都标注了对应的可复现代码。

> 约定：本文中的"精修"指 Rietveld 全谱精修；"线宽分析"指 Scherrer /
> Williamson-Hall。两者适用条件不同，不要混用。

---

## 0. 数据准备

1. 从仪器软件导出 **两列或三列文本**（2θ、强度、可选标准差），或 `.xrdml` / `.ras`。
2. 不要手工改数据；任何裁剪都记录在清单里。
3. 确认波长（Cu Kα1 = 1.54056 Å，Kα2 = 1.54439 Å，比例 0.5）。

```python
from xrdrefine import load_pattern
pattern = load_pattern("sample.xy")
```

---

## 1. 扣背景

- 有非晶鼓包时优先 **SNIP**，窗口给到 60–120。
- 若坚持用多项式（Jade 习惯），阶数 6–8，并检查低角是否被"吃掉"。

```python
from xrdrefine.preprocess import remove_background
corrected, background = remove_background(pattern, method="snip", iterations=80)
```

**判据**：扣背景后低角鼓包应基本消失，主峰两侧基线接近 0。

---

## 2. 寻峰与峰形拟合

```python
from xrdrefine import peaks
idx = peaks.find_peaks(corrected, prominence_sigma=6, height_sigma=4)
fits = peaks.fit_all_peaks(corrected, idx)
fits = peaks.select_reliable_peaks(fits)   # 丢弃低 r² 与重复检测
```

**判据**：
- 每个拟合峰 r² > 0.9；
- 相邻峰中心距 ≥ 1.5×FWHM（否则视为重叠，交给 Rietveld）；
- 峰位与 PDF 卡片偏差 < 0.05°。

---

## 3. 晶粒尺寸与应变

**必须先扣仪器展宽**。用 LaB6 或 Si 标样测同一台仪器的 U、V、W：

```python
from xrdrefine.size_strain import caglioti_fit, williamson_hall
cag = caglioti_fit(standard_fits)          # U, V, W
wh = williamson_hall(fits, wavelength=1.54056, K=0.9)
```

**判据**：
- W-H 的 R² > 0.8；
- 截距为正（否则尺寸为无穷大，说明展宽被高估）；
- 尺寸与 TEM/谢乐数量级一致。

**失效区间（必须知道）**：
- D > ~1 μm：样品展宽小于仪器展宽，线宽分析不可靠；
- 强重叠峰：单峰拟合病态；
- 未剥 Kα2：会系统性地把双线当展宽。

这些情况请直接做 Rietveld。

---

## 4. Rietveld 精修

### 4.1 控制文件

两条路：

1. **已有 `.pcr`**（推荐）：直接改参数与释放顺序，`xrdrefine` 负责运行与解析。
2. **从结构生成**：`xrdrefine.rietveld.pcr.write_pcr`。

```python
from xrdrefine.rietveld import FullProfRunner
run = FullProfRunner().run("sample.pcr", workdir=".")
print(run.result.rwp, run.result.cells)
```

### 4.2 参数释放顺序（务必分阶段）

1. 标度因子
2. 零位 + 背景
3. 晶胞
4. 峰形 U、V、W
5. 不对称
6. 原子坐标 / 占位
7. 温度因子

每放一组就跑一次，**Rwp 变差就回退**。不要一次性全放开。

### 4.3 质量判据

- Rwp < 15%（实验室数据，峰形良好）；
- GoF（χ²）接近 1；
- 差值曲线无系统性起伏；
- 晶胞 e.s.d. 合理（不是 0.00000）；
- 占位率不越界（0–1），温度因子为正。

---

## 5. 出图

```python
from xrdrefine.plotting import plot_rietveld, save_figure
import matplotlib.pyplot as plt
plot_rietveld(x, yobs, ycalc, difference=yobs-ycalc, bragg_positions=positions, rwp=rwp)
save_figure(plt.gcf(), "figure.png")
```

期刊惯例：黑空心圆=实测，红线=计算，蓝线=差值，竖线=布拉格位置，
右上角标注 Rwp。

---

## 6. 可还原

```python
from xrdrefine.provenance import Manifest
m = Manifest(kind="rietveld", parameters={"stage": "full", "K": 0.9})
m.add_input("sample.xy")
m.add_output("figure.png")
m.write("manifest.json")
m.reproduce_script(".")
```

投稿附件里放 `manifest.json` + 复现脚本，审稿人可逐项复核。
