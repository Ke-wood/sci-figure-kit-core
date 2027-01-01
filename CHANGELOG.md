# Changelog

## 未发布

- **P2.7.16**。新增 Excel、CSV 和 TSV 副本导入，允许先检查并清洗格式异常值。原生组合图左右排点按绘图区、点径和描边避让。新增 PlantGrowth 项目验收及 R 和 SVG 独立核查。

- **P2.7.15**。右侧属性栏可跟随 Graph 和 Layout 选区，按对象提供快捷操作。个人图型比较支持临时统一线性 Y 轴与双击局部放大。工作台新增命名布局、紧凑双栏、底部标签和自定义快捷键。

- **P2.7.14**。个人图型库支持左右停靠、随图切换、画布悬停预览、按目标数据组拖放和 2–4 个图型的联动比较。可见区域优先绘制，项目内存缓存可复用压缩预览。

- **P2.7.13**。个人图型库新增当前数据缩略图、拖放确认、逐组映射、分类、星标、搜索和单图型 JSON 导入导出。Graph 选择器可筛选内置、个人与已启用的兼容 Mod 图型。

- **P2.7.12**。Graph 支持命名编组、锁定位置、解组和跨数据组复用。个人图型库可保存单组或多组原生图层组合，套用时保留目标数据、误差定义和显著性结果。

- **P2.7.11**。Graph 原生图层新增点选与框选多层、联合拖动、等间距、左右半区和镜像雨云排布。比较结果、观测与误差定义沿用目标图。每次操作可整体撤销。配套使用 Mods 519ce41 或更新版。

- **P2.7.10**。Graph 的「图层直调」支持原生层和副本横拖、宽度手柄、浮动属性工具条与透明预览。支持取消、撤销及设置中的独立吸附和对齐线开关。并排系列需要 Mods c172bb9 或更新版。

- **P2.7.9**。分组图支持重复添加原生图层、组内拖动排序、跨图复制配置和按组名管理单条比较。副本使用目标组的原始观测和区间。配套使用 Mods 11faab6 或更新版。

- **P2.7.8**。原生分组图层支持逐组显隐、叠放、颜色、线宽及透明度。Welch 与单因素 ANOVA 图支持按原始观测组合分布图层、独立横移和空心点排布。显著性沿用已保存比较。配套使用 Mods 973d35d 或更新版。

- **P2.7.7**。Graph 支持自定义图层排序、显隐、批量透明度、跨图复制和 SVG 画布直编。Layout 可对所选分图共享图例和组色，独立标注可随分图移动、缩放并保留撤销历史。使用新绑定或局部图例的项目需新版工作台读取。

- **P2.7.6**。Graph 和 Layout 新增双向图层树、框选及对齐。支持 SVG 与 PNG 图层定位、共轴组选择、分图尺寸批改、误差线与显著性样式快捷操作、实时灰度校样及投稿提示。沿用现有撤销历史和分析快照。

- **P2.7.5**。Analyze 支持按设计分类、搜索方法、查看非空观测数和实时输入提示。Graph 在图库旁显示来源结果表及选中图形，可调整分栏宽度，保留新建、替换、撤销与放大查看。

- **P2.7.4**。主表支持切换多级表头、冻结行列标题、拖动子列宽度、整组选择与批量填充。新增选区清洗预览和单表分析的会话级延时重算。原有分组窗口、项目格式与手动运行入口保留。

- **P2.7.3**。Column 和 Grouped 新增多级表头与重复值编辑器。Excel 粘贴支持两行表头及重复子列预览转换。表格侧栏显示关联结果状态，支持核对与重算。旧项目保持原表格式。

- **P2.7.2**。Graph 和 Layout 增加属性分区、选中对象工具条及键盘微调。项目树支持跨表、分析、图形与整页的双向追踪。列管理支持分组样本摘要、列调整预览和整步撤销，保留原表格格式及快捷键。

- **P2.7 工作台第一轮**。新增 FigureStudio-P2.cmd、Ctrl+K 命令与对象查找、F11 专注画布、分类图标、属性定位和固定倍率缩放。图型图库支持搜索、放大和逐图检查。AI 本机连接单独显示，Plugin 与 Mod 管理仍各自独立。原 P1 启动方式保留。

- **mod 软开关**：新增 `mod.py disable / enable / status [--json]`。
  `disable` 只把 `_state.json` 里的 `enabled` 写成 `false`，**不 `pip uninstall`、
  不删任何文件**；该 mod 随即从 `mods/INDEX.md` 与 `references/routing-mods.md`
  消失，`enable` 立刻恢复。`enabled` 缺省为 `true`，现有 `_state.json`
  无需迁移即可照常工作。硬卸载 `remove` 行为不变。

## 0.2.0

下载路径全部可配，仓库自身自包含。

- **下载源可选**：`--source official|tuna|ustc|aliyun`，或逐项 `--pip-index` /
  `--cran-mirror` / `--bioc-mirror` / `--conda-channel`；环境变量
  `SCI_FIG_SOURCE` 等同样生效。选择写进 `envs.json`，**装 mod 时沿用同一套源**
  （`mod.py sources`）。`official` 对 pip 是「不传 `--index-url`」，即尊重你自己的
  `PIP_INDEX_URL` / `pip.ini`。
- **离线目录**：`--offline-dir` 指向 `wheels/` + `cran/`，全程不联网。
- **R 版本不再写死**：CRAN 只保留最新一版安装器，`R-4.6.1-win.exe` 已经 404。
  现在列目录 + 逐个 HEAD 验真取最新的能下的（镜像的目录页可能过期，阿里云就是），
  下载带重试；要钉版本用 `--r-version`。
- **修好四个 `install_*.sh`**：里面是未替换的 `{root}` 占位符，照跑会建出名叫
  `{root}` 的目录。现在它们只是 `install/bootstrap.py` 的薄壳。
- **自包含审计**：`check_workbench.py`、`workbench.py` 的写死盘符改为跟着
  `SCI_FIG_ROOT` 走；`check_repo_hygiene.py` 新增两条闸门 —— shell 里不许有
  `{root}` 占位符，以及把 `SCI_FIG_ROOT` 指到临时目录跑一遍 `bootstrap --dry-run`，
  输出里不许再出现别的根目录（字符串能骗过去，行为不能）。
- 顺带：`sources.py` 会拒绝能闭合 R 字符串的 URL 字符；本地目录自动归一成
  `file://` 仓库。

## 0.1.0

首个公开版本。

- 三套隔离后端 + 路由表 + 逐后端实测 API 文档
- mod 系统：`list / available / show / add / install / verify / update / remove / routes`
- 18 个 mod：绘图风格（ggpubfigs、paperfig、sci-figure）、配色（paletteer、khroma、
  colorcet、palettable）、统计（pydeseq2、limma、clusterprofiler、wgcna、drc、
  ssdtools、mixture-tox）、软件桥（prism、spss）、网络毒理（network-tox）、
  富集模板（enrichment-gseapy）
- 绘图工作台：项目结构、模板契约、六道出图闸门、矢量字体检查
- 跨机器安装器：自选安装根目录，写 `envs.json` 供 skill 自定位
