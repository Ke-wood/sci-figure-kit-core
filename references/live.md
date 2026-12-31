# P2.7 · 本机实时协作

## 直接在工作台使用

在右侧 AI 助手中选择已有的 Codex 或 Claude CLI。问答仅返回文字。协作预览先检查修改建议，确认后执行。直接编辑画布可自动应用当前 Graph 或 Layout 的一条修改，使用同一套历史记录撤销。项目操作和推断分析仍走确认流程。勾选结果摘要后，协作提示可包含结果、组名、图层文字和 SVG 元素 ID。发送前可检查内容。不会把本机连接码发给模型。

## 连接独立客户端

打开目标项目，点击 AI 助手右上角的「本机连接」，选择「本机 · 只读」或「本机 · 可编辑」。按需允许结果摘要和画面读取。点击「开启连接」和「复制连接码」。点「返回对话」不会中断连接，结束共享时请进入连接页点「断开」。这一步不需要启动其他模型。仅将连接码提供给可信的同一用户本机进程，避免将它写入消息、脚本、日志或项目。切换项目、重新加载或关闭窗口会撤销连接。切换项目内的对象会改变当前目标，客户端必须重新读取状态。

在已打开的 PowerShell 中，复制连接码后执行下列命令。用本机入口指定的 figkit 解释器和 Core 下的 figure.py。

```powershell
$env:SFK_SESSION = (Get-Clipboard -Raw).Trim()
python -I figure.py live state
python -I figure.py watch 60
```

watch 在指定秒数内轮询，只输出变化的状态，每行一个 JSON 对象。读取包含当前项目内的对象名、来源链、选区、方法、图层、部分 SVG 元素信息和版本。不会提供原始表格内容、文件路径、其他项目、AI 草稿或历史。图名、图层文字、分组、SVG 内容、结果和画面可能包含敏感标识，请在授权时考虑。断开后旧码失效。

## 调用

通过 `python -I figure.py live request.json` 或 `python -I figure.py live -` 传入 UTF-8 请求。SDK 使用 `kit.live(request,session=code)` 或 `kit.watch(session=code,seconds=60)`。连接码也可由 SFK_SESSION 提供。进程需要 PySide6 环境，可用 SCI_FIG_QT_PYTHON 指定。

```python
import sci_figure_kit as kit

state = kit.live()
assert state["context"]["object"] == "graph"
command = {"op":"graph","style":{"title":"Pilot cohort","theme":"muted"}}
request = {"action":"preview","revision":state["revision"],"command":command}
proposal = kit.live(request)
print(proposal["preview"])
# 确认符合目标后，沿用原版本提交，禁止以新版本自动重试旧指令。
if state["writable"]:
    kit.live(dict(request,action="apply"))
```

preview 验证参数，返回拟修改的属性或计划。apply 提交并刷新工作台。统计和渲染会异步完成，需要重新读取 busy、context.result_ready、context.render，并通过画面或结果核对。写入与工作台手动操作共用项目保存设置。开启自动保存时，已应用修改会写入本地项目。

以下为 command 的独立示例。每条操作前先核对当前对象和最新 revision。操作切换对象、修改数据、文件冲突或工作台忙碌时，过期请求会被拒绝。

```jsonl
{"op":"analyze","extension":{"id":"sci-figure/anova"},"unit":"animal","graph":false}
{"op":"new_graph","name":"Mean comparison"}
{"op":"graph","view":"bar","style":{"grid":false}}
{"op":"graph","extensions":[{"id":"sci-figure/bars"},{"id":"ggpubfigs/flank"}]}
{"op":"graph","edits":[{"layer":0,"ids":["caption"],"changes":{"text":"Pilot cohort"}}]}
{"op":"layout","panels":[{"index":0,"x":8,"y":10,"w":75,"h":60}]}
{"op":"undo"}
{"op":"redo"}
```

- analyze 在当前表上调用已登记且兼容的 Mod 分析。先核实实验单位、设计和方法假设。graph 为 false 时只创建结果。复杂设计使用工作台 Analyze。
- new_graph 从当前结果创建关联图，或从当前图复制独立样式。既有结果不重新计算。撤销和重做适用于图形与布局外观，新建的项目对象由项目管理操作处理。
- graph 支持当前结果兼容视图、属性、Mod 和已保存 SVG 图层。Layout 的位置以 mm 计。索引从零开始，表格选区边界从 1 开始。
- 通过 `{"action":"elements","revision":"…","layer":0,"offset":0}` 分页查看 SVG 元素，每页 50 项。通过 `{"action":"canvas","revision":"…"}` 读取单独授权的图形或 Layout 画面，返回 Base64 PNG。用于核对当前可见区域，出版文件继续用 SVG 或 PDF。
- 本机接口不执行任意代码、访问任意路径、删除对象或改写原始单元格。详见 [离线接口](adapters.md) 与 [SVG 编辑](svg.md)。


## P2.6.1 · 跨图修改与前后对照

在侧栏选择「协作预览」，勾选「附结果、图层文字与项目图名」。此项会向所选模型提供结果摘要、当前图层文字和项目画布名称。可以要求 AI 一并修改多个现有 Graph 和 Layout。收到建议后选择「预览建议」，在顶部切换对象查看修改前后图像和属性变化。两侧都从已有数据和分析快照生成，Layout 对照会包含同批次的图形修改。确认会应用列表中全部步骤。即使开启直接编辑，侧栏的跨对象批次也需确认。

本机外部客户端连接前需要单独勾选「跨对象协作」。读取 state 的 context.canvases 获取此项目的图形和排版 ID。只读连接可以使用 preview 获取属性差异，或用 review 将建议送至侧栏供人确认。review 不会直接写入，断开连接会取消尚未处理的外部建议。可编辑连接还可以用 apply 直接提交。以下示例只发送建议。

```python
import sci_figure_kit as kit

state = kit.live()
graphs = [x for x in state["context"]["canvases"] if x["kind"] == "graph"]
# 示例假定项目中的前两张图就是指定对象。真实任务请逐一核对名称、来源与 ID。
assert len(graphs) >= 2
steps = [
    {"target": item["id"], "command": {"op": "graph", "style": {"grid": False, "theme": "muted"}}}
    for item in graphs[:2]
]
req = {"action": "preview", "revision": state["revision"], "command": {"op": "batch", "steps": steps}}
print(kit.live(req)["preview"]["diff"])
kit.live(dict(req, action="review"))
```

一个批次支持 1 至 24 条 graph 或 layout 命令，相同目标按顺序叠加。Mod 组合和 SVG 编辑沿用单图格式。批次不修改原始表格，不包含新建对象、统计计算和导出。先完成分析并确认快照可用，再修改图形。任一步校验失败会标明步骤，之前的步骤不写入项目。提交后绘图仍异步进行。属性预检不能排除全部渲染问题，提交前应在下拉列表逐张核对，提交后也应检查实际画面。

「AI 操作记录与批次撤销」显示本项目会话最近 100 条已执行操作，可查看最近批次对照，最多保留 12 个批次的撤销历史。批次前的单图撤销栈随整批撤销一起恢复。手动修改后请先撤销后续改动，避免覆盖人工工作。项目重载或关闭会清除会话记录，已保存图形随项目保留。常规项目历史仍按原流程保存。

外部读取记录用 `{"action":"history"}`。撤销和重做使用最新 revision 搭配 `{"op":"undo_batch"}` 和 `{"op":"redo_batch"}`，可先 preview 再 apply。切换项目必须重新建立连接。

## P2.6.2 连续任务

在 AI 助手选择「协作预览」，开启「附结果、图层文字与项目图名」。先检查发送内容。选中来源表时可要求从表分析，或导入同型的新文件。选中分析或图形时可复用同一结果，生成多张独立图和关联 Layout。收到建议后点「预览建议」，在「任务概览」和「完整参数」中核对来源、单位、配对、独立重复、统计设计和误差。

例如，选中 Long 表，明确数据来自三个独立组，每只动物只有一个观测，且已确认 one-way ANOVA 的假设适用。可以提出以下要求。

> 导入另一份同型 CSV，实验单位为 animal。做 one-way ANOVA，保留原始点和均值的 95% CI。用同一结果创建点图和柱图，横向排成两列，检查后导出 SVG。

本机客户端需要开启「跨对象协作」。先读 state，在表的 context.extensions 中确认方法存在。只有 preview 和 review 接受 workflow，包括可编辑连接。review 仅送审，不能代替确认。GUI 协作和独立客户端都不会自动选择输入或输出路径。

```python
import sci_figure_kit as kit

state = kit.live()
assert "sci-figure/anova" in state["context"]["extensions"]
cmd = {
    "op": "workflow",
    "import_name": "New observations",
    "analysis": {"name": "Treatment comparison",
                 "extension": {"id": "sci-figure/anova"}, "unit": "animal"},
    "graphs": [{"name": "Observations", "view": "dot"},
               {"name": "Means", "view": "bar", "style": {"title": "Exposure"}}],
    "layout": {"name": "Figure 1", "columns": 2},
    "export": True
}
req = {"action": "preview", "revision": state["revision"], "command": cmd}
print(kit.live(req)["preview"])
kit.live(dict(req, action="review"))
```

- 去掉 import_name 会分析当前表。指定该字段时先由本机用户选文件，支持带首行列名的 UTF-8 CSV、TSV 和 XLSX。Excel 另选工作表。采用当前表型，新建独立数据表，不覆盖当前表。外部 preview 的 import_pending 表示文件尚未本地校验。选定后确认窗口展示前五行，使用选定时的数据副本。持续同步仍用外部文件关联。
- 仅分析时使用空 graphs，省略 layout 和 export。复用当前分析或当前图的来源时，省略 analysis 和 import_name。仅创建单图时也可省略 layout。最多 8 张候选图，每张有独立名称和可选 view、style、points、extensions。图型和可用参数随分析方法而变。已有画布的精修、SVG 元素编辑仍可使用 batch。
- 工作台先在临时页面计算，停止、分析失败、来源变化或图形参数校验失败均不追加对象。分析成功后新增对象，图形渲染异步进行。生成的对象保留项目关联，可手工调整。workflow 会进入操作记录，批次撤销只适用于 batch。
- 启用 export 需要 Layout。整页预览成功后展示投稿检查，人工选择 SVG、PDF 或 PNG 的新文件名。返回工作台、渲染或导出失败时保留已创建对象。外部客户端可读取当前 Layout 的 context.proof_ready，授权结果摘要后读取 context.checks。需核实实际输出，不能把送审成功当作分析或导出完成。

## P2.6.3 选图与视觉复核

1. 在「确认连续任务」中保留默认的「写入项目前并排预览并选择图形」。统计运行时可停止，候选图逐张显示进度、名称与检查提示。每张使用同一份来源结果，可点「放大查看」核对标注。初次渲染采用单图尺寸，组图后的实际比例和间距请在 Layout 再检查。
2. 勾选至少一张再继续，未勾选的候选图不会写入项目。Layout 按原先顺序重排，列数最多等于保留的图数。单图渲染失败时可选择其他成功的图。取消选图会放弃本次所有新增对象。关闭并排预览可直接沿用原有异步绘图流程。
3. 单图检查沿用绘图器的文字、配色和区间检查，另提示空白画面或单侧留白超过 25% 的情形。自动提示有局限，尤其是刻意留白、复杂分组、遮挡和已导入的图层，需要人工复核。
4. 选择 Graph 或 Layout 后，在 AI 助手勾选「仅本次附当前画布」，用「发送内容」检查图片与提示词。画布截图可能包含敏感标签、原始点和数值，将交给所选 CLI。切换对象或发送一次后会清除勾选，图片不写入工作台对话库。CLI 和模型需要支持图像输入。附图会把直接编辑降为协作预览。未附图时仍可使用文字协作。外部本机连接的画面授权与此开关相互独立。
5. 在本次任务创建的对象中，勾选「附最近两轮」和「附结果、图层文字与项目图名」再继续协作。提示中包含最近流程仍存在的对象，并在历史有空位时补充同一提供方的原始任务对话。例如“保留我改好的颜色，只把刚才两幅图的 Y 轴标题统一成 Response”。先检查发送内容，再检查 AI 提议的差异。

在 AI 助手的「流程」菜单选择「收藏上次流程」。模板在个人配置目录的 flow-templates.sqlite3 中独立保存，含本次保留的图形、名称、分析参数及排版选项，不保存输入文件、分析结果或对话。名称与样式参数本身可能包含研究信息。后续手工编辑不自动写回模板。复用时先选择兼容的数据表或结果，再点模板名称。名称冲突会自动编号，输入文件和导出位置重新选择，运行前仍需确认。

「撤销整次任务」按时间倒序撤销本会话最近 12 次流程新增的对象，返回之前的来源。项目或结果变化时会拒绝撤销，需先处理后续修改。重新打开项目会清空撤销记录。已导出的文件和收藏的模板保持不变。
