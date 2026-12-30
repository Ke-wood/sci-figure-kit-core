# Figure Studio 协作接口

操作正在运行的窗口见 [本机实时协作](live.md)。下文为离线调用。

在 figkit 环境用 Core 中的 figure.py。相对路径从调用者的工作目录解析。用新目录存每个结果，保留已打开的项目。CLI 以 UTF-8 JSON 输出，退出码非零时查看 error 和 detail。协议字段 schema 可省略，当前值为 sci-figure/adapter/1。

## 探索与读取

```text
python -I figure.py discover
python -I figure.py discover oneway
python -I figure.py inspect first/project
python -I figure.py run request.json
python -I figure.py run -
```

最后一种从标准输入读取一个 JSON 对象。discover 提供源码位置、版本、Mod 状态、方法、可用表型和视图。方法登记不代表外部环境就绪。inspect 支持数据表目录、统计结果目录、图目录和项目。读取项目的 objects，以 id 定位分析。使用已保存内容，打开中的未保存改动不会自动同步。

## 数据与统计

以下每行代表一次独立调用。Long 的 UTF-8 CSV 表头为 Group,Response。示例假定独立实验单位为动物，需按真实设计调整。One-way ANOVA 只进行总体检验。

```jsonl
{"action":"table","source":"data.csv","dest":"data","layout":"Long"}
{"action":"analyze","source":"data","method":"oneway","unit":"animal","dest":"stats"}
{"action":"inspect","source":"stats"}
{"action":"graph","source":"stats","dest":"first"}
{"action":"graph","source":"stats","dest":"second","view":"bar","points":false}
{"action":"project_result","source":"first/project","analysis":"Analysis 1","dest":"saved"}
```

analyze 可直接读取 CSV，options 接受对应分析计划的附加参数。结果包含清单、来源、统计和估计表。作图前校验清单。project_result 恢复含快照的分析，描述图则按原表和原误差定义重新汇总。需要样本信息表或上游分析的复杂设计，可从工作台准备完整 request.json 再调用 analyze_request，独立请求出图设 project 为 false。domain 接受 discover 中 domains 指定的方法和 CSV 列，生成输入快照、manifest 和 results，尚未生成可编辑项目。

## 自由绘图与组图

```jsonl
{"action":"graph","source":"data","split":"right","dest":"cloud"}
{"action":"graph","source":"data","view":"dot","style":{"fine":{"layers":{"A":["points","no_center","no_error"],"B":["bar","box"]},"press":{"profile":"nature","legend":"auto","smart":true}}},"dest":"mixed"}
{"action":"graph","source":"stats","layers":[{"kind":"text","space":"axes","x":0.12,"y":0.9,"text":"Trial"}],"dest":"hybrid"}
{"action":"intervals","source":"bounds.csv","dest":"bounds"}
{"action":"layout","graphs":["first","cloud"],"dest":"panels","options":{"columns":2,"width":183,"height":150,"dpi":300}}
{"action":"export_layout","source":"panels","dest":"page","formats":["pdf","svg","png"]}
```

原始分组图默认 Mean ± SD。外部区间表列名为 label,estimate,low,high,interval，校验后原值作图，不拟合模型。split 选择点在箱体左侧或右侧。fine.layers 按真实组名组合 bar、box、points、density、half、no_center、no_error。纯点例子仅在明确要求时使用。支持的组间布局、宽度、偏移和图层顺序见 desktop/composition.py。数值横轴保留原位置。

原生图和混合图可在工作台打开输出下的 project 文件夹。layout 接受 1 至 24 个单图项目的外层目录，尺寸单位为 mm。export_layout 需要 PySide6 环境，可用 SCI_FIG_QT_PYTHON 指定解释器。多页时传 page 的 ID。导出前确认快照有效，导出后检查 warnings.json。

## Python SDK 与自定义绘制

让 Core 根目录位于 Python 模块搜索路径，使用受信任的本地脚本。JSON 只接受数据。项目重开时不运行自定义代码。

```python
from pathlib import Path
import sci_figure_kit as kit

def overlay(ctx):
    assert ctx["api"] == "sci-figure/renderer/1"
    yield dict(kind="line", name="Guide", x=[0,1], y=[.72,.72],
               space="axes", color="#AC5027")

kit.graph(Path("stats"), "annotated", renderer=overlay)
```

Hybrid Graph 的回调返回 line、points、band、text、svg 或 image 图层。优先用 kit.import_layer 导入 SVG，详见 [矢量编辑](svg.md)。坐标可为 data 或 axes。原生部分和叠加层分别保存，内容或来源改变时须核对自定义层是否仍适用。R 或 Python 输出的 PNG 可用 kit.image_layer(png_bytes, extent=(0,1,0,1), space="axes") 固定在画布，内部元素不单独可编辑。

Custom Renderer 直接调用 kit.custom(table_or_result, dest, renderer)。回调接收 source 和 result，返回 Matplotlib Figure，自由定义坐标系、嵌套子图及标记。输出含输入、元信息、PDF、SVG、PNG。保留脚本以便重绘。该路径没有原生图元编辑，需进入工作台排版时优先导入支持的 SVG，保留可编辑矢量元素。完整例子见 desktop/check_custom.py。

用 `python -I scripts/check_adapter.py 新目录` 生成端到端示例。
