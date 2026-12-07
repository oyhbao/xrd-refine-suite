---
name: xrd-refinement
description: >
  XRD 精修三软件联合工作流（FullProf + Jade + Origin）：原始数据只读保全、精修由
  FullProf 软件执行、Jade 走文件桥与固定步骤、Origin 走 COM 出图，全程可还原、可更新。
  凡是用户提到「精修」「Rietveld」「XRD 拟合」「FullProf」「Jade」「Origin 出图」
  「晶胞参数」「晶粒尺寸」「应变」「两相定量」「峰形」「Rwp」「CIF 精修」，或给出
  XRD 谱/`.pcr`/`.sum`/`.prf` 并要求得到可发表数据时，必须先加载本技能。
whenToUse: >
  任何 XRD 精修、峰形拟合、晶胞/尺寸/应变分析、FullProf 控制文件与结果处理、
  Jade 操作与结果回读、Origin 出版图导出，以及"这个数怎么来的/数据有没有被改/
  能不能复现"的追问。用户说"精修一下""做个 Rietveld""算晶胞""算晶粒尺寸"
  "出个精修图""用 FullProf/Jade/Origin 联合做"时触发。
---

# XRD 精修（FullProf + Jade + Origin 联合）

本技能把实验室真实流程固化下来：**Jade 找相 → FullProf 精修 → WinPLOTR 导出 → Origin 出图**。
`xrdrefine` 只做三件事：保全原始数据、准备/交接输入输出、把结果解析成可发表数字。
**精修物理一律由 FullProf 完成，不用 Python 重算。**

---

## 0. 铁律

1. **原始数据零改动**：先 `DataVault.register + stage`，所有计算只在副本上；
   结束必须 `verify` 通过。任何会写原始文件的路径都是错的。
2. **精修必须用软件**：Rietveld 只认 FullProf 的 `.sum`；不许用 Python 拟合冒充
   Rietveld，不许手抄 Rwp。
3. **Jade 不假装被驱动**：本机 Jade 无 COM 接口，只能"生成可读文件 + 明确步骤 +
   回读导出峰表/干净谱"。不许声称自动操作了 Jade GUI。
4. **报数带不确定度**：晶胞给 e.s.d.，峰位/FWHM 给拟合标准误，Rwp 同时给
   Rp/Rexp/χ²。
5. **区分适用区间**：线宽分析（Scherrer/W-H）只用于峰可分辨、D < ~1 μm；
   超出必须走 Rietveld。
6. **完整过程**：必须同时交出「工程四件套 + 结果 + Origin 工程文件」，
   缺一不算完成。
7. **可还原 + 可更新**：每次正式分析生成 `joint_manifest.json`；定期
   `xrdrefine update` 检查新版本。

---

## 1. 本机环境（已确认）

| 组件 | 路径 / 版本 |
|---|---|
| 仓库 | `D:\deepseek harness\deepharness\xrd-refine-suite` |
| Python 包 | `xrdrefine` 0.2.2（editable 安装） |
| FullProf | `C:\FullProf_Suite\fp2k.exe`（7.30） |
| Jade | `C:\Program Files (x86)\MDI Jade 6\jade6.exe`（6.5，无 COM；可用 `JADE_EXE` 覆盖） |
| Origin | `C:\Program Files\OriginLab\Origin2024\Origin64.exe`（COM 可用，`originpro` 已装） |
| 合法模板 | `C:\FullProf_Suite\Examples\LaB6rx.pcr`（厂商自带，实测 Rwp≈21.4%） |

换机器：`pip install -e "<repo>"`；设 `FULLPROF_EXE`。

---

## 2. 联合流程（一条命令或分步）

### 2.1 一条命令

```python
from xrdrefine import run_joint_workflow
res = run_joint_workflow(
    raw_path, workdir,
    template_pcr=existing_pcr,          # 你已在 FullProf 里建好的 .pcr
    origin_image=workdir + "/rietveld.png",
    origin_project=workdir + "/rietveld.opju",
    run_origin=True,                    # Origin COM 出图并保存 .opju
)
print(res.unchanged, res.results["Rwp"])
```

CLI：

```bash
xrdrefine joint sample.dat work/ --template sample.pcr --origin --origin-image work/fig.png
```

### 2.2 分步（更可控）

**① 保全数据**

```python
from xrdrefine.vault import DataVault
v = DataVault(workdir); rec = v.register(raw); staged = v.stage(rec)
```

**② Jade（人工 + 文件桥）**

```python
from xrdrefine.engines import jade
jade.write_input(pattern, workdir + "/jade_input.txt")   # Jade 可直接打开
# 需要时：jade.launch(path) 打开 Jade，操作者按 jade.procedure() 执行
peaks = jade.read_export("Jade_peaks.csv")               # 回读导出的峰表
```

Jade 步骤（本机 6.5 实测）：Read Pattern → Wavelength Cu Kα →
Fit Background（6–8 项，注意 10–25° 非晶鼓包）→ Find Peaks →
Fit Peak Profile（pseudo-Voigt）→ Search/Match（Bi Fe O）→ Report → Peaks → Save。

**③ FullProf（软件精修）**

```python
from xrdrefine.engines import fullprof
run = fullprof.run_template(template_pcr, dat_path, workdir)
run.result.rwp, run.result.cells, run.result.atoms   # 全部来自 .sum
```

需要改晶胞/释放参数时，用 `PcrDocument` 在副本上改，**绝不改原始 `.pcr`**：

```python
from xrdrefine.pcref import PcrDocument
doc = PcrDocument.load(template_pcr)
doc.set_cell(a=5.65, c=13.82)
doc.write(workdir + "/edited.pcr")
```

**④ WinPLOTR 等价导出 + Origin**

```python
from xrdrefine import project
prf, reflections = project.load_project(workdir, stem)
project.write_multicolumns(workdir + "/multicolumns.txt", prf, reflections)
# Origin COM（配色默认 paper-small-2025：黑圈/红线/蓝线/黄绿刻度）
from xrdrefine.engines import origin
origin.plot_rietveld(prf.two_theta, prf.y_obs, prf.y_calc, difference=prf.y_diff,
                     bragg_positions={"R3c": pos_a, "Pbnm": pos_b},
                     rwp=run.result.rwp, theme="paper-small-2025",
                     out_image="rietveld.png", out_project="rietveld.opju")
```

**配色必须与目标期刊一致**（`xrdrefine.themes`）：实测=黑色空心圆、计算=红、
差值=蓝、布拉格=黄（第一相）/绿（第二相）。多相时用 dict 逐相给位置与颜色。

**⑤ 收尾**

```python
v.assert_untouched()
```

### 2.3 一次运行必须产出的东西（缺一不可）

- `project/`：**PCR、CIF、SUM、HKL**（另附 DAT/PRF/OUT）与 `project_manifest.json`；
- `multicolumns.txt`：2θ、Yobs、Ycalc、Yobs−Ycalc、背底 + **布拉格位置**（来自 `.hkl`）；
- `results.json` / `results.csv`：Rwp/Rp/Rexp/χ²、**晶胞 ± e.s.d.**、原子参数、相含量、Bragg R；
- `rietveld.opju` + `rietveld.png`：**Origin 工程文件**与图；
- `jade_checklist.md`：仅在需要 Jade 补强时生成；
- `joint_manifest.json`：哈希、参数与数据保全证明。

少任何一项都不算"完整处理过程"。

### 2.4 Jade 补强判定（FullProf 先行）

先跑 FullProf。若 `Rwp` 超过闸门（默认 15%）、`GoF` 远离 1、或 FullProf 报硬错误：

1. 流程写出 `jade_checklist.md` 与 `jade_input.txt`，并明确标注**当前结果未达发表标准**；
2. 在 Jade 里：扣背景 → 寻峰 → 峰形拟合 → 看残差；
3. `File → Save → Primary pattern as *.txt`（干净的 2θ/强度两列）；
4. 把这份 txt 交回，重跑 FullProf。

不得把未过闸门的结果包装成"已精修完成"。

---

### 2.5 多相精修（R3c+Pbnm、Pm-3m+R3c 等）

两相不是"多写一个相块"就完了：

1. **每相必须有独立的精修码**。FullProf 把重复的非零 code 当约束，两相共用
   `11.00` 会被绑在一起。用 `sanitise_multi_phase` 一次修好；
2. **择优取向先复位**（Pref1=1.0、code=0），失控的 Pref1（如 146）会直接发散；
3. **次要相晶胞固定到文献值**（`constrain_phase_cell`），只放它的标度/原子。
   放它自由跑会漂移并吸收背景失配，把相含量虚高；
4. 先精修两相标度 + 主相晶胞，再逐步放原子/温度因子；
5. 结果**逐相**报：相含量、晶胞 ± e.s.d.、原子、Bragg R、反射数；
6. 用 `fraction_check` 校验相含量和 = 100%，用 `rwp_gain` 说明第二相是否值得。

```python
from xrdrefine.multiphase import sanitise_multi_phase, constrain_phase_cell

def edit(doc):
    sanitise_multi_phase(doc, ncy=30)
    constrain_phase_cell(doc, 1, (5.61328, 5.64697, 7.97114, 90, 90, 90))

res = run_joint_workflow(raw, work, template_pcr=two_phase_pcr,
    edit_control=edit, origin_image="rietveld.png",
    origin_project="rietveld.opju", run_origin=True)
for ph in res.results["phases"]:
    print(ph["name"], ph["fraction_percent"], ph["bragg_r"], ph["cell"]["a"])
```

**判据**：第二相的 Bragg R 若很差（>50%），即使相含量看起来"合理"也不能直接
写进论文——要把该相晶胞固定到文献值、改善背景，或明确标注"约束不足"。

---

## 3. 质量闸门（论文级）

- Rwp < 15%（实验室数据、峰形良好）；GoF 接近 1；
- 差值曲线无系统性起伏；
- 晶胞 e.s.d. 非 0；占位 0–1；Biso > 0；
- 空间群写法用 FullProf 习惯：`R 3 c`、`F m -3 m`、`P b n m`；
- `.dat` 必须固定列宽（用 `write_dat`），否则大数值被截断；
- 参数释放顺序：标度 → 零位+背景 → 晶胞 → U/V/W → 不对称 → 原子坐标/占位 → 温度因子；
  每步跑一次，Rwp 变差就回退。

---

## 4. 常见故障

| 现象 | 根因 | 处理 |
|---|---|---|
| `FindFMT: separator missing` | `.pcr` 列宽被破坏 | 不要手改文本；用 `PcrDocument` 列位替换 |
| `NO REFLECTIONS FOUND` | 空间群写法或 2θ 范围不对 | 改 `R 3 c` 这类写法；核对 Thmin/Thmax |
| Yobs 小 100 倍 | `.dat` 变宽/制表符 | 用 `write_dat` 固定列宽 |
| Rwp 卡 30%+ | 低角非晶鼓包未建模 | 加大 SNIP 窗口；或单独拟合鼓包；或换背景模型 |
| Jade 打不开文件 | BOM/CRLF | 只用 `jade.write_input`（无 BOM、LF） |
| Origin COM 失败 | 未装 `originpro` 或无授权/实例僵死 | 杀残留 Origin64 进程；或 `export_fallback` 并注明"非自动出图" |
| Origin 图只有 0–10 空轴 | `add_plot` 未挂数据 | 用 `plotxy` 先画首条，再 `add_plot` 追加 |

---

## 5. 更新

```bash
xrdrefine update            # 查看是否有新版本
xrdrefine update --apply    # 执行更新
```

技能文件与仓库同步：`skill/xrd-refinement/SKILL.md`。若仓库已更新而本机技能旧，
把仓库里的 SKILL.md 覆盖到 `~/.dsh/skills/xrd-refinement/`。

---

## 6. 交付物

1. 原始文件（未改）+ `joint_manifest.json`（含前后哈希）；
2. `project/` 四件套与 `project_manifest.json`；
3. `results.json/csv`：Rwp/Rp/Rexp/χ²、晶胞 ± e.s.d.、尺寸/应变 ± e.s.d.；
4. `multicolumns.txt`（可导入 Origin）；
5. `rietveld.opju` + `rietveld.png`；
6. "这些数字怎么来的"说明。

---

## 7. 参考

- 仓库：https://github.com/oyhbao/xrd-refine-suite
- 工作流：`docs/workflow-jade-fullprof-origin.md`
- 中文 SOP：`docs/sop-zh.md`
- 发表检查表：`docs/publication-checklist.md`
- 自检：`reports/selfcheck.md`
