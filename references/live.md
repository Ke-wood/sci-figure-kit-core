# P2.6 · 本机实时协作

## 直接在工作台使用

在右侧 AI 助手中选择已有的 Codex 或 Claude CLI。问答仅返回文字。协作预览先检查修改建议，确认后执行。直接编辑画布可自动应用当前 Graph 或 Layout 的一条修改，使用同一套历史记录撤销。项目操作和推断分析仍走确认流程。勾选结果摘要后，协作提示可包含结果、组名、图层文字和 SVG 元素 ID。发送前可检查内容。不会把本机连接码发给模型。

## 连接独立客户端

打开目标项目，选择 AI 助手底部的「本机 · 只读」或「本机 · 可编辑」。按需允许结果摘要和画面读取。点击「开启连接」和「复制连接码」。这一步不需要启动其他模型。仅将连接码提供给可信的同一用户本机进程，避免将它写入消息、脚本、日志或项目。切换项目、重新加载或关闭窗口会撤销连接。切换项目内的对象会改变当前目标，客户端必须重新读取状态。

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
