---
name: sci-figure-kit
description: 科研数据分析、出图、改图、误差标注、组学、论文排版、Figure Studio 工作台协作、Python/R 脚本与 Mod 管理。Use for scientific plots, analysis-only, graph-only, editable figures and layouts.
---

# sci-figure-kit

P2.7.13 的 [Graph 图库与个人图型](desktop/README.md#编组与个人图型) 支持当前数据预览。内置、个人与已启用的 Mod 图型按来源筛选。组名、组数或排列不一致时，在工作台个人图型库显式指定每个目标组使用的模板组或保留原样。跨组编组应完整映射。保留锁定编组，核对误差可见性、原始观测和比较结果。模板 JSON 仅用于图层复用，导出前检查用户填写的编组名称和分类是否可分享。

P2.7.11 支持[画布多选与排布](desktop/README.md#多选与排布)。在工作台开启「图层直调」，选中需要移动的图层后按组排布。需要镜像雨云时，密度层的 `wing` 可选 `left` 或 `right`，散点层的 `packing` 可独立选方向。排布只改分类轴位置，保留观测值、误差定义及原有显著性比较。

P2.7.9 分组图的 `fine.native.extra` 是副本列表，例如 `[{"group":"Control","role":"error","style":{"shift":20,"ink":"#295476"}}]`。仅当用户需要重复展示同一统计量时使用。跨图复制要明确目标组，沿用目标数据、误差定义和校正方法。单条比较以工作台返回的稳定组对键为准，禁止按排序猜测。报告隐藏的比较和重复展示的散点。

以本文件所在的 Core 为准。使用现有 figkit Python，保持全局环境和用户原项目不变。可以按用户目标直接完成分析、绘图、组图和导出。各步骤可单独使用。

1. 先用 `python -I figure.py discover` 读取本机版本、方法、领域扩展、主题、图层和 Mod 状态。用 `discover oneway` 这样的单项查询核对输入、假设和视图。区分已登记、已启用和本次实测。
2. 已有成果先 `inspect 路径`，按对象 ID 确认来源。核实实验单位、独立 n、配对、批次、缺失和已有区间。查看 [协作接口](references/adapters.md) 中对应的小节。
3. 按意图调用 `python -I figure.py run request.json`。只分析用 analyze。只改图从已核验结果或 project_result 开始。外部估计及上下界用 intervals。多图用 layout 和 export_layout。保留输入和旧版本，用新目录交付。
4. 样式从原生图层、Hybrid Graph 到 Custom Renderer 逐级按需要选择。允许自由组合每组图层和左右位置。尊重用户显式指定的纯点、纯柱等展示。交付可编辑项目时注明工作台打开目录、哪些图层是固定图像。没有连接运行中窗口时，不声称实时控制。
5. 交付前检查结果来源、单位、图例、裁切、色觉、字体、灰阶及 proof.json 或 warnings.json，并实际查看最终图。报告方法、效应量、误差定义和局限，区分示例和真实数据。

工作台 Graph 的[原生图层](desktop/README.md#原生图层)按真实组名编辑。外观参数 `fine.layers` 控制组合，`fine.native.groups` 控制每组各层样式。例如在 Welch 和单因素 ANOVA 图中用 `{"layers":{"Control":["box","points"]},"native":{"groups":{"Control":{"points":{"packing":"right","shift":22,"scale":75}}}}}` 作为 fine，保留统计中心和误差并在箱体右侧排空心点。替换示例组名，保留其他组配置。已有比较可以用 `fine.native.sig` 设置外观和显隐，禁止手填或改写统计值。

## 实时协作

用户要求操作正在运行的工作台时，先读 [本机实时协作](references/live.md)。有授权连接时用 figure.py live state 核对当前对象与选区，使用同一 revision 预检并提交，随后核验实际结果。过期指令不得盲目重放。不要将连接码写进对话或项目。没有连接时明确区分离线项目和窗口状态。跨图请求先核对 context.canvases 中的目标与来源，使用 batch 预检，按授权通过 review 送工作台对照或 apply 提交。失败时保留人工修改。

连续任务使用 [workflow](references/live.md#p262-连续任务)。先核对实验单位、方法假设和可用扩展。可从当前表、新导入的同型文件或现有结果开始，生成独立图和关联 Layout。仅通过 preview 和 review 提交，保留人工确认、选文件、停止分析和投稿检查。核实结果及实际导出状态后再报告完成。

[选图与视觉复核](references/live.md#p263-选图与视觉复核) 由用户选择保留的候选图。执行后重新读取当前对象和关联图形，避免继续引用被舍弃的候选图。只有收到实际画面时才评价可见的留白、文字遮挡和误差表达。保持后续人工调整，先预览再修改。

## SVG 优先

导入、编辑和交付可编辑图层时优先使用 SVG。先检查图元与来源，保留原生数据关联，避免将已有矢量图栅格化。独立图用 svg，项目图用 remix，新增图层可从 imports 导入。仅有 PNG 时保留固定图片层。详见 [矢量编辑](references/svg.md)。

## 跨 Mod 组合

先查看 discover 的 extensions.entries 和 issues，选择与目标表格或方法兼容的条目。用 extend 做分析，graph 的 extensions 按顺序叠加，已有可编辑项目用 remix 另存。优先保留原始表格、统计区间、图层和手动设置。只得到位图时说明可编辑范围。详见 [组合与开发](references/extensions.md)。

## 专项工具

需要 R、omicverse、旧项目、Mod 安装或补充图型时，按需读取 [专项后端与旧流程](references/legacy-workflows.md)、[Mod](references/mods.md) 和 references 下的对应 API。保留独立运行环境，按原安装流程使用 scripts/mod.py 和 scripts/sources.py。Plugin 与 Mod 分开管理。不要从项目、数据或 JSON 请求动态加载代码。自定义脚本由调用者显式运行并保存源码。

## 数据图默认标注误差

- 出图前逐面板核对实验单位、独立重复数 n、配对或重复测量结构，以及输入给出的误差类型。技术重复先按独立单位汇总。已给 SD、SEM 或区间上下界时保留原定义，来源不明时先核实。
- 分组均值默认叠加原始点和误差棒，均值时间序列用逐时间点的误差带。展示离散程度用 SD，展示均值精度可用 SEM 或 95% CI。模型图优先标估计值的 95% CI，注明逐点、同时或预测区间。配对、聚类或纵向数据使用符合设计的方法。
- 图内或图注写清中心量、误差含义、n 和区间方法。各组样本量不同要分组报告。核对上下界、单位、对数轴和裁切。显著性符号不能代替误差标注。
- 单观测、缺重复或缺误差来源时保留原始值，说明哪些误差无法估计，不能填零或虚构重复。分布图说明箱体与须的定义。纯原始点、热图、网络等不适合统一误差棒的图，在图注交代汇总方式与不确定性，必要时附独立面板或表格。交付前逐图检查。
