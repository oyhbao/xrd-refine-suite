# xrdrefine — 可还原的 XRD 精修工具包

**打通 MDI Jade、FullProf 与 Origin 的科研级精修工作流。**

实验室 XRD 精修通常散落在三个互不相通的界面里：Jade 扣背景/寻峰/物相检索，
FullProf 做 Rietveld，Origin 画图。数字是真的，但"这个数怎么来的"往往只
存在于操作者的记忆里，投稿时很难自证。

`xrdrefine` 把这条路径显式化：

* 每一步都是有名字、有参数的函数；
* 每个输出都带不确定度；
* 每次运行都能生成 SHA-256 可还原清单与复现脚本；
* 图形按期刊惯例输出（实测/计算/差值 + 布拉格位置刻度）。

---

## 功能一览

| 能力 | 模块 | 状态 |
|---|---|---|
| 读取 Bruker/Rigaku/PANalytical/FullProf/文本数据 | `xrdrefine.io` | 稳定（文本、`.xrdml`、`.ras`、FullProf `.dat`/`.prf`） |
| SNIP / 多项式扣背景、Kα2 剥离、平滑 | `xrdrefine.preprocess` | 稳定 |
| 噪声自适应寻峰 | `xrdrefine.peaks` | 稳定 |
| 赝 Voigt 拟合（带标准误） | `xrdrefine.peaks` | 稳定 |
| Scherrer / Williamson-Hall / Caglioti | `xrdrefine.size_strain` | 稳定 |
| 由指标化峰精修晶胞 | `xrdrefine.lattice` | 稳定 |
| FullProf 控制文件、执行、`.sum` 解析 | `xrdrefine.rietveld` | 运行器与解析器稳定；生成器已用真实 `fp2k` 验证可跑 |
| 正向模拟（结构 → 谱） | `xrdrefine.simulate` | 稳定（用于自检） |
| 出版级绘图 | `xrdrefine.plotting` | 稳定 |
| Origin 导出 + LabTalk 脚本 | `xrdrefine.export` | 稳定 |
| 可还原清单 + 复现脚本 | `xrdrefine.provenance` | 稳定 |

Bruker `.raw` / `.brml` **不做**原生解析：容器格式专有，没有参考文件就无法
验证，宁可明确报错并提示导出文本或 `.xrdml`，也不提供一个"可能读错"的
解析器。

---

## 安装

```bash
git clone https://github.com/oyhbao/xrd-refine-suite.git
cd xrd-refine-suite
python -m pip install -e ".[dev]"
```

FullProf 为可选项；运行器会自动查找 `fp2k.exe`，也可用 `FULLPROF_EXE`
或参数显式指定。

---

## 快速开始

```python
from xrdrefine import load_pattern, analyze_pattern

pattern = load_pattern("BFO_H1.dat.dat")
report = analyze_pattern(
    pattern,
    background="snip",
    instrument_u=0.008, instrument_v=-0.004, instrument_w=0.006,
)
print(report.williamson_hall["size_A"], report.williamson_hall["strain"])
```

```bash
xrdrefine info    BFO_H1.dat.dat
xrdrefine analyze BFO_H1.dat.dat -o report.json
xrdrefine plot    BFO_H1.prf -o figure.png
xrdrefine refine  BFO_H1.pcr --workdir .
```

---

## 工作流映射

| 手工步骤 | 界面 | 可复现替代 |
|---|---|---|
| 扣背景 | Jade `Fit Background` | `preprocess.snip_background` / `polynomial_background` |
| 寻峰 | Jade `Find Peaks` | `peaks.find_peaks`（噪声自适应） |
| 峰形拟合 | Jade `Fit Peak Profile` | `peaks.fit_peak`（带 e.s.d.） |
| 尺寸/应变 | Jade `Size & Strain Plot` | `size_strain.williamson_hall` |
| Rietveld | FullProf 界面 | `rietveld.FullProfRunner` + `.sum` 解析 |
| 出图 | Origin | `plotting.plot_rietveld` 或 `export.write_rietveld_for_origin` |

Jade 的 Plus 模块（WPF 精修、晶胞精修、Easy Quant）受授权限制；
`xrdrefine` 直接替代这些计算本身，而不是去驱动 GUI。

---

## 自检结果

`python benchmarks/run_selfcheck.py` 会生成
[`reports/selfcheck.md`](reports/selfcheck.md)。代表性结果：

| 层级 | 真实 D | 回收 D | 误差 | 真实应变 | 回收 | 误差 |
|---|---:|---:|---:|---:|---:|---:|
| 峰级 | 300 Å | 300.0 Å | 0.0 % | 0.0010 | 0.001000 | 0.0 % |
| 整谱 | 300 Å | 300.4 Å | +0.1 % | 0.0010 | 0.001000 | 0.0 % |
| 整谱 | 600 Å | 575.9 Å | −4.0 % | 0.0006 | 0.000513 | −14.5 % |

失效区间在报告中明确写出：超大晶粒与强重叠峰必须交给 Rietveld，而不是
线宽分析。

`tests/` 含 41 项单元/集成测试，包括每个空间群的**算符闭包检验**与每个
元素的 `f0(0)=Z` 校验。

---

## 可还原契约

```python
from xrdrefine.provenance import Manifest

m = Manifest(kind="bfo_williamson_hall", parameters={"background": "snip", "iterations": 60})
m.add_input("BFO_H1.dat.dat")
m.write("manifest.json")
m.reproduce_script(".")
```

清单记录输入哈希、包/numpy/scipy 版本、FullProf 可执行文件哈希与全部参数；
`xrdrefine verify manifest.json` 可逐项复核。

---

## Agent 技能

`skill/xrd-refinement/SKILL.md` 是一个 DeepSeek Harness 技能：只要出现
「精修 / Rietveld / FullProf / Jade / 晶胞 / 晶粒尺寸 / Rwp」这类任务，
agent 会自动按本仓库的流程执行。安装：

```bash
cp -r skill/xrd-refinement ~/.dsh/skills/
```

技能里写死了几条硬规则：先加载工具链、报数必带不确定度、严格遵守线宽
分析的适用区间、进论文的每个结果都要有可还原清单。

---

## 引用与许可

若本工具对发表有帮助，请通过 [`CITATION.cff`](CITATION.cff) 引用。
FullProf 本身需单独引用（Rodríguez-Carvajal, *Physica B* **192**, 55, 1993）。

MIT 许可，见 [LICENSE](LICENSE)。
