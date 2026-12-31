# sci-figure-kit（核心）

> 三套隔离的绘图/分析后端 + 分层阅读 + 可装载 mod。
> 本仓库**只含内核**：路由、API 文档、工作台、装载器、安装器。
> 具体能力（差异表达、剂量反应、配色包、Prism/SPSS…）在
> [`sci-figure-kit-mods`](https://github.com/Ke-wood/sci-figure-kit-mods)。

**不碰你的全局 Python，不改 PATH。**

## 桌面工作台

使用新版 [Figure Studio P2.7](desktop/README.md) 时，在 Windows 上双击仓库根目录的 `FigureStudio-P2.cmd`。需要安装独立的 Qt 依赖。可用 Ctrl+K 查找命令或项目对象，F11 切换专注画布。实时 AI 协作见[连接与权限](references/live.md)。

### P1 兼容入口

Windows 在组装目录双击 FigureStudio.cmd，或用 figkit 解释器运行 scripts/studio.py。无需浏览器、API 密钥或 AI 客户端。旧命令行工作台继续可用。

1. 点击“示例”和“生成预览”检查安装。导入带列名的 CSV、TSV、xlsx，或从 Excel / WPS 复制单块区域后点“粘贴数据”。xlsx 读取当前活动工作表，公式与错误值需先在表格软件中核对并粘贴为值。可选 Excel 组件用 figkit 的 pip 安装 openpyxl==3.1.5、defusedxml==0.7.1 和 et-xmlfile==2.0.0 到同级 ../p1-libs/table。
2. 分组点图和柱图选择分类 X 与数值 Y。折线和线性拟合选数值 X、Y，可加系列列。表格显示前 500 行，双击编辑，Ctrl+Z 撤销。计算使用整表，文件原件保持不变。
3. 独立原始观测留空误差列，确认实验单位，选择 SD、SEM 或双侧 95% t 区间。折线按每个 X 分别计算。汇总数据用均值作 Y，直接指定 SD 或 SEM 列，可附 n。不会倒推样本量。线性回归要求独立、同方差、正态残差，显示均值逐点 95% 区间。配对与完整重复测量到设计页选择相应类型。缺测纵向和聚类设计请单独建模。
4. Ctrl+Enter 生成预览。切换黑白、单栏或双栏后重新预览。校验通过再保存，每次输出新的 projects/Figure-* 目录，含 PNG、PDF、可编辑 SVG、HTML、输入快照、绘图脚本、settings.json、analysis.json 和 estimates.csv。报告包含数据，分享前核查敏感字段。
5. 通过 project.json 重开副本。旧项目读取当前数据，不执行原项目中的自定义代码。旧命令行可继续编辑和重渲染可信项目。用 scripts/studio_data.py 表格路径 settings.json 输出目录 可批量复用同一配置。用 scripts/check_studio.py 回归测试。

### 数据、设计、分析与样式

- 数据页选择原始观测或汇总列。设计页可填实验单位，分析页填写 X 与 Y 单位。请勿勾选独立观测来绕过限制。
- 独立原始分组可选两两双侧 Welch 检验。比较表记录前组减后组、未多重校正的 95% 区间、自由度、原始 P 和全体两两比较的 Holm 校正 P。显著阈值为 0.05。共享字母表示未检出差异，不表示等效。括号只标显著比较。组数较多请看 comparisons.csv。
- 普通线性回归报告斜率区间、训练 RMSE 和留一交叉验证 RMSE。某折无法估计时验证误差留空。只有勾选两轴为同一可比量并填入一致单位才能显示 1:1 线。置信带针对均值，不能用于单个新观测的预测。
- 含 drc 的组装版可选单系列 LL.4。需要至少五个不同正剂量，连续响应、独立同方差误差和适合的曲线形状。R 进程返回曲线均值、逐点 95% 区间、相对 ED10/50/90 与 Delta 区间。图上保留输入点。检查是否存在外推，不能把 ED 当作安全阈值。
- 样式页可换黑白、色板、网格、英文统计标注和栏宽。会话内只改样式或点图与柱图互换时复用上次核验的结果。输入、方法、结果表或分析代码变化时重算。项目中的 analysis.json 记录设计、假设、版本、诊断与结果摘要。工作台与离线报告都显示统计结果。
- 复核可运行 scripts/check_analysis.py --dose、scripts/check_restyle.py、scripts/check_studio_ui.py 和 scripts/check_workbench.py。前者需双库组装及 R 后端，桌面测试需 Excel 组件。

### 选择设计和图型

|数据与目的|操作|限制与解释|
|---|---|---|
|同一实验单位的两个条件或多个水平|设计页选择两条件配对或完整重复测量，指定 ID 和条件 X，原始值为 Y。用点图或柱图。|按 ID 连线，误差为各条件的边际误差。可选双侧配对 t 检验和全体两两 Holm 校正。假定实验单位独立、差值近似正态。缺配对、重复单元和恒定差值不强行推断。没有拟合纵向混合模型。|
|两个交叉分类因素的原始观测|X 与系列为两因素，Y 为测量，设计页选平衡双因素。|每格至少两个独立重复且数量相同，固定效应、正态同方差误差。主效应及交互作用报告 F、自由度、未校正 P 和偏 η²。先检查交互作用。|
|矩阵与分面|长表用 X、系列、Y 三列。可指定 SD 或 SEM 汇总列做描述展示。|热图默认无格线并标均值、误差和 n。分面点图共用 Y 轴。切换图型保留结果表。|
|不知道选什么图|指定列和实验设计后，到设计页点“检查条件并推荐图型”。|先筛选输入、前提和运行环境。默认按分析方向排序，个人默认、项目选择、临时手选依次优先。预览时仍会验证模型及数值。|

在设计页可主动保存个人图型与样式，写入工作台目录 studio-preferences.json。该文件不保存数据路径、ID、单位、检验、独立性声明。保存的项目参数优先。英文轴名仅映射常用字段，手填标题始终优先。切换配色、单系列黑白、显著性标注和热图格线时复用上一份可核验的结果。analysis.json 的 presentation 字段保留图型、尺度、单位、配色、标注、模板版本与摘要。

命令行使用 figkit 解释器，在组装目录运行以下示例。推荐模式只列出候选和排除原因。settings.json 至少提供 x、y 和研究设计。原始独立观测显式指定 independent 为 true。design 支持 independent、paired、repeated、factorial。配对与完整重复测量需指定 subject 列。分析方向 domain 可选 general、time、regression、dose、matrix。

~~~text
python scripts/studio_data.py data.csv settings.json --recommend
python scripts/studio_data.py data.csv settings.json output --defaults --chart dot
python scripts/check_policy.py
python scripts/check_designs.py
~~~

## 为什么分两个仓库

| 仓库 | 内容 | 为什么分开 |
|---|---|---|
| **sci-figure-kit**（本仓） | SKILL.md · references · scripts · install · `mods/` 空架子 | 内核要小、要稳定、要被信任 |
| **sci-figure-kit-mods** | 每个 mod 的清单、文档、模板 | mod 更新频繁，且第三方内容多 |

好处是三条：

1. **内核不带 mod 内容** —— `SKILL.md` 不会因为多装一个 mod 而变长；
2. **mod 可以独立更新** —— `mod.py update` 只动 mod 目录；
3. **信任边界清楚** —— 内核只有装载器，mod 永远不能提供 shell 命令。

## 分层阅读

模型不会一次读完全部文档，而是按层展开：

```
SKILL.md            内置后端 + 工作流（不含任何具体 mod）
  └─ mods/INDEX.md  已装载 mod 的一页索引，每个 1–2 句（自动生成）
      └─ mods/<id>/docs.md   命中后才读，含实测调用块
          └─ references/<backend>-api.md   最后才读
```

`INDEX.md` 由 `python scripts/mod.py index` 生成，**装 / 卸 mod 时自动刷新**；
写新 mod 时只需要把 `summary` 和 `routes[].intent` 写好，索引就自动成型。

## 安装

```bash
git clone https://github.com/Ke-wood/sci-figure-kit-core && cd sci-figure-kit-core
python install/bootstrap.py --root ~/sci-fig      # 或 D:/app
python scripts/check_envs.py                      # 期望 11 PASS
```

只要绘图、不装 R 与单细胞：

```bash
python install/bootstrap.py --root ~/sci-fig --only figkit
```

### 已经有 R / Python？不会重复装

默认 `--r-mode auto` 先找机器上已有的 `Rscript`（`RSCRIPT` / `R_HOME` / PATH / 常见目录），
找到就**复用**——不下载安装器、不装第二套 R，只把包装进 `<root>/R/library` 这个独立库。

```bash
# 没找到时会提示：
#   没检测到已有 R，将安装一套。若你其实已经装了 R，加 --r-mode reuse --r-path <Rscript> 复用即可。
python install/bootstrap.py --root X --r-mode reuse --r-path "C:/Program Files/R/R-4.6.1/bin/Rscript.exe"
```

Python 只用来建 venv（不下载解释器）；conda 用你现有的、建一个 prefix，不动 base 环境。
细节见 [`install/README.md`](install/README.md)。

### 下载源自己选

默认官方源，国内或内网一条命令换镜像：

```bash
python install/bootstrap.py --root X --source tuna      # 清华；还有 ustc / aliyun
python install/bootstrap.py --list-sources              # 看全部预设
```

单项也能换（`--pip-index` / `--cran-mirror` / `--bioc-mirror` / `--conda-channel`），
或者 `--offline-dir` 完全离线。选择会写进 `envs.json`，之后装 mod 沿用同一套源。

> R 版本不写死在代码里：CRAN 只保留最新一版安装器，写死会 404
> （`R-4.6.1-win.exe` 已经 404，现在只有 4.6.2），所以装的时候现查目录。

## 装 mod

```bash
# 1 从 mods 仓库取一个 mod 目录
cp -r ../sci-figure-kit-mods/mods/pydeseq2 mods/

# 2 装载（写环境 + 记状态 + 自动刷新索引）
python scripts/mod.py install pydeseq2 --yes

# 3 看索引
cat mods/INDEX.md
```

其他命令：

```bash
python scripts/mod.py list
python scripts/mod.py update --check      # 上游有新版本吗
python scripts/mod.py update --yes        # 更新全部（或指定 id）
python scripts/mod.py verify [id]
python scripts/mod.py remove <id> --yes
python scripts/mod.py routes              # 重建 routing-mods.md
```

## 内置能力（不需要 mod）

| 领域 | 能力 |
|---|---|
| 图型 | 火山 / 森林 / ROC / 生存 / 热图 / UMAP / UpSet / 多面板 / 基因结构 |
| 配色 | 期刊色板（ggsci）、感知均匀色标（cmcrameri）、viridis |
| 分析 | 单细胞流程（omicverse）、富集（gseapy）、生存（lifelines）、统计检验与回归 |
| 工作台 | 项目目录 + 六道出图闸门（尺寸 / 缺字 / U+2212 / 矢量字体） |

## 已验证

- `check_envs.py` **11/11**（三套环境 + 中文渲染 + mod 一致性）
- `check_mod_guard.py` **81/81**（装载器对抗用例，CI 每次跑）
- `check_workbench.py` **20/20**（工作台闸门；**clone 下来就能跑**，不依赖 mods 仓库）
- `check_repo_hygiene.py`：无本机路径 + 把 `SCI_FIG_ROOT` 指到临时目录跑一遍
  `bootstrap --dry-run`，输出里不许出现别的根目录
- `mod.py index` 在空 `mods/` 下生成「当前没有已装载的 mod」；装一个 mod 后自动出表

## 目录

```
SKILL.md              代理入口：内置路由 + 工作流 + 纪律
mods/INDEX.md         已装载 mod 索引（自动生成）
mods/README.md        怎么装 / 怎么写 mod
mods/_template/       新 mod 骨架
references/           路由、API 实测、配色、图型配方、工作台、排错
scripts/              check_envs · mod.py · workbench.py · sources.py · installers
install/              跨机器安装器（自选安装根目录）
.github/workflows/    CI：编译 + 卫生 + 81 条安全用例 + 清单可加载
```

## 许可

MIT（见 `LICENSE`）。mod 与其指向的第三方库保留各自许可证。

## 双库装配

两个干净 Git 检出可用 python scripts/assemble.py ../mods ../runtime-v1 装配到新目录。
可追加 --only drc shap 选择扩展。保留旧目录即可回滚。assembly.json 记录双库提交和装配时文件摘要。
装配只复制代码，不安装依赖。配置好 SCI_FIG_ROOT 后使用 scripts/mod.py doctor 只读检查已装项，
用 index 和 routes 刷新本机视图。独立测试命令为 python scripts/check_assembly.py ../mods。

### 按领域发现扩展

python scripts/mod.py discover visual environment 同时列出绘图与环境领域已启用的常用方案。
其他可用领域为 omics、model、software 和 literature。加 --all 可查看手选、实验和目录中未启用项，
加 --json 可获得各项的 ID、摘要、模式和启用状态。分组只整理入口，不自动选择分析方法或修改环境。
Bioconductor 更新检查按本机 BiocVersion 系列与配置镜像查询，未知版本不推断升级。

### 配色与标签检查

在装配目录用 figkit 的 Python 运行 scripts/visual_qc.py --out palettes-v1，输出到新目录。
每组从上到下为原色、线性化 sRGB 相对亮度生成的灰度、R colorspace 的 deutan 模拟。
只比较内置和启用扩展中的代表性色板。仅合并用途、顺序和取样色值完全一致的条目，记录全部来源。
模拟不能保证无障碍，灰度相近时还应增加点形或线型。Colorcet 色图来源 https://github.com/holoviz/colorcet （CC BY 4.0）。
脚本路径加入 Python 搜索路径后，布局完成时调用 visual_qc.place_labels(ax, texts) 可选用 adjustText，
返回调整前后相交标签对数。未安装时保留原位置。不要用此函数移动误差线、数据点或坐标轴。

## P1 独立依赖入口

组装后优先使用同一运行目录下的 scripts/run_layer.py 调用以下四个扩展。它只给对应子进程设置搜索路径，启动前核对版本和实际加载位置。裸解释器和旧项目继续使用原配置。未准备独立库时先说明状态，不把基础库的结果当作新版本的输出。

|后端|增量库|本机对照|
|---|---|---|
|figkit|gseapy 1.3.2|离线集合数值对照，统一成员输出顺序|
|omicverse|pydeseq2 0.7.0、scverse-misc 0.1.8|两组合成数据六列对照，含同一拟合回退，检查依赖和 omicverse 导入|
|r|rms 8.3-0、Hmisc 5.3-2、paletteer 1.7.1|系数与校准表，2545 套离散色板|

首次准备时在运行目录的同级新建 p1-libs。基于现有通过环境检查的 Windows 后端，分别用对应解释器执行以下命令。独立库仅存增量，与基础环境共享其余依赖。先检查各自的 pip check，旧环境与候选环境都应通过。R 使用 4.6 的 CRAN Windows 二进制包，安装到 p1-libs/r，三个版本须符合上表。若镜像已更新请使用对应的历史二进制包。安装后逐项运行不带脚本的版本检查。

~~~text
<figkit-python> -m pip install --target ../p1-libs/figkit --only-binary=:all: --no-deps gseapy==1.3.2
<omicverse-python> -m pip install --target ../p1-libs/omicverse --only-binary=:all: --no-deps pydeseq2==0.7.0 scverse-misc==0.1.8
python scripts/run_layer.py figkit
python scripts/run_layer.py omicverse
python scripts/run_layer.py r
python scripts/run_layer.py r mods/rms/templates/nomogram.R --demo --boot 30 --seed 37 --out demo
~~~

自定义目录在后端名之前传 --root。只运行可信脚本。该入口隔离依赖搜索路径，不能隔离脚本的文件权限。回退时使用原解释器或 run_r.py，保留项目结果与增量库。
