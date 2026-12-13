---
name: xrd-refinement
description: >
  XRD 精修三软件联合工作流（FullProf + Jade + Origin）：原始数据只读保全、精修由
  FullProf 执行、Jade 走文件桥或等价模拟、Origin 出工程图，全程可还原、可复核。
  凡是用户提到「精修」「Rietveld」「XRD 拟合」「FullProf」「Jade」「Origin 出图」
  「晶胞参数」「晶粒尺寸」「应变」「两相定量」「峰形」「Rwp」「CIF 精修」，或给出
  XRD 谱 / `.pcr` / `.sum` / `.prf` 并要求得到可发表数据时，必须先加载本技能。
---

# XRD 精修（FullProf + Jade + Origin 联合）

精修物理一律由 FullProf 完成，不用 Python 重算。本技能只做三件事：
保全原始数据、准备/交接输入输出、把结果解析成可发表数字。

## 0. 硬性要求（验收标准）

完整版与逐条验证方式见仓库 `docs/requirements-zh.md`，摘要如下：

1. 精修由 FullProf 完成；Rwp 只认 `.sum` 的加权值，禁止用无权公式重算。
2. 两相模型 R3c + Pm-3m，名义成分按用户给出的化学式（如 0.7BFO–0.3BT + 1.5 mol% MnO₂）。
3. 最终图必须由 Origin 出（`.opju` + `.png` 成对），不得用其它绘图库冒充。
4. 图版式对齐参考图一：三行两列，(a)(b)(c) 全谱、(d)(e)(f) 放大。
5. 全谱图必须含：实验点、计算线、差值线、布拉格刻度行（单相一行、双相两行）、相名图例、Rwp。
6. 放大图必须含：实验点、拟合线、分峰曲线、布拉格刻度、hkl 标注、指向欠拟合位置的箭头。
7. 分峰用高斯，峰位/半高宽/面积可调；面积占比代表该区域的结构含量。
8. 放大区域的调整必须同步到全谱，两处用同一组峰参数。
9. 差值曲线与布拉格刻度上下分开，不得连成斜线。
10. 所有步骤在软件中执行；不能驱动时必须等价模拟（Jade → `engines.jade_wpf`）。
11. 不越界：分辨率不足不得强行拆峰；局部面积占比与全谱相含量分开表述。
12. 每个数字标注来源（文件、行、公式），经得起审稿核查。

## 1. 铁律

1. **原始数据零改动**：先 `DataVault.register + stage`，所有计算只在副本上；
   结束必须 `assert_untouched()` 通过。
2. **精修必须用软件**：Rietveld 只认 FullProf 的 `.sum`。
3. **Jade 不假装被驱动**：本机 Jade 6.5 无 COM；用 `engines.jade_wpf` 做等价
   全谱拟合，或走 `engines.jade` 的文件桥 + 人工步骤，并在结果里注明。
4. **报数带不确定度**：晶胞给 e.s.d.，峰位/FWHM 给拟合标准误，Rwp 同给 Rp/Rexp/χ²。
5. **完整过程**：工程四件套 + 结果 + Origin 工程，缺一不算完成。

## 2. 本机环境

| 组件 | 路径 / 版本 |
|---|---|
| 仓库 | `D:\deepseek harness\deepharness\xrd-refine-suite` |
| Python 包 | `xrdrefine`（editable 安装） |
| FullProf | `C:\FullProf_Suite\fp2k.exe`（7.30） |
| Jade | `C:\Program Files (x86)\MDI Jade 6\jade6.exe`（6.5，无 COM） |
| Origin | `C:\Program Files\OriginLab\Origin2024\Origin64.exe`（COM 可用） |

## 3. 流程

### 3.1 FullProf 精修

```python
from xrdrefine.rietveld.runner import FullProfRunner
run = FullProfRunner(timeout=900).run("sample.pcr", workdir="work")
run.result.rwp, run.result.phase_fractions, run.result.cells
```

参数释放顺序：标度 → 零位+背景 → 晶胞 → U/V/W → 不对称 → 原子坐标/占位 → 温度因子；
每步跑一次，Rwp 变差就回退。可用 `scripts/staged_refine.py`。

### 3.2 Rwp 与相含量

```python
from xrdrefine.report import sum_summary, region_residuals
summary = sum_summary("work/sample.sum")          # 加权 Rwp，权威值
stats = region_residuals(x, obs, calc, {"main": (30.5, 32.5), "weak": (38.0, 40.0)})
```

`region_residuals` 是无权重值，只用于**模型间相对比较**，不能当 Rwp 报告。

### 3.3 Janes 等价（不能驱动 Jade 时）

```python
from xrdrefine.engines.jade_wpf import whole_pattern_fit, write_wpf_report
result = whole_pattern_fit(pattern, wavelength=1.54056, source="sample.dat")
write_wpf_report(result, "out/")   # peaks.csv + curves.csv + report.json
```

剖面拟合，不是 Rietveld；`area_percent` 为局部峰面积占比。默认保留 Cu Kα2。

### 3.4 分峰（放大图用）

```python
from xrdrefine.report import deconvolve, write_components
r = deconvolve(x, y, n_peaks=2, window=(30.5, 32.5), centers=[31.585, 31.678])
write_components("components.csv", r)
```

峰位间距小于仪器 FWHM 时，第三峰会归零或为负——此时只能报可分辨峰数。

### 3.5 Origin 出图

```python
from xrdrefine.engines import origin
origin.plot_rietveld(...)   # 生成 .opju + .png
```

多图层定位不稳时，改为「每面板一张图 + `Graph → Merge Graph Windows`」。

## 4. 质量闸门

- Rwp（`.sum`）< 15 % 且 GoF 接近 1；差值无系统起伏；
- 晶胞 e.s.d. 非 0；占位 0–1；Biso > 0；
- 双相：两相 Bragg R 都要报，相含量和 = 100 %；
- 分区对比要报：主峰区与弱峰区分别的 rwp_unweighted，避免「整体好、局部差」被忽略。

## 5. 常见故障

| 现象 | 根因 | 处理 |
|---|---|---|
| `FindFMT: separator missing` | `.pcr` 列宽被破坏 | 用 `PcrDocument` 列位替换 |
| Rwp 卡 30 %+ | 模型/成分不匹配 | 先查残差分布，再改成分或背景 |
| `.prf` 出现假缺口 | 解析在坏行中断 | 已修复：跳过坏行 |
| Jade 打不开文件 | 两列格式被拒 | 用经典 ASCII（`write_jade_classic`） |
| Origin 图层堆叠 | `layer.left/top` 不生效 | 单面板出图 + Merge Graph |

## 6. 交付物

1. 原始文件（未改）+ 哈希记录；
2. `project/`：PCR、CIF、SUM、HKL、PRF、OUT；
3. `results.json/csv`：Rwp/Rp/Rexp/χ²、晶胞 ± e.s.d.、相含量 ± e.s.d.；
4. Origin `.opju` + `.png`；
5. 「这些数字怎么来的」说明。
