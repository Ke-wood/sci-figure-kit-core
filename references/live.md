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
